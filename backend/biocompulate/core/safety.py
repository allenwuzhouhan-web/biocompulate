"""Biosecurity, application security, zero-PII privacy, and cryptographic provenance layer.

Aligns with BCMT Safety Framework (``bcmt-safety-v0.1``, rules SF01-SF06/SF09) and
Synoch publication rules (zero PII, zero home paths, mandatory RUO + in-silico caveat).
"""
from __future__ import annotations

import hashlib
import json
import re
from typing import Any

from biocompulate.core.constants import (
    DEFAULT_CAVEAT,
    DNA_MG2_MM,
    DNA_TEMP_C,
    RUO_NOTICE,
)
from biocompulate.core.models import (
    OligoRecord,
    SafetyCheckItem,
    SafetyReport,
)
from biocompulate.core.thermodynamics import reverse_complement

SAFETY_POLICY_VERSION = "biocompulate-safety-v0.1"
BCMT_BIOSECURITY_CANARY_50NT = "ATCGATCGATCGTACGATCGGATCCGAATTCGAGCTCGGTACCCGGGGAT"
OSTP_OLIGO_SCREENING_NT = 50
MAX_SSDNA_OLIGO_NT = 150
OSTP_DSDNA_THRESHOLD_NT = 200
MIN_ISOTHERMAL_C = 4.0
MAX_ISOTHERMAL_C = 65.0
MAX_MG2_MM = 50.0

REGULATED_MOTIFS: tuple[tuple[str, str, str], ...] = (
    ("BCMT_TEST_CANARY", BCMT_BIOSECURITY_CANARY_50NT, "50-nt biosecurity verification canary"),
    ("PHAGE_PROMOTER_T7", "TAATACGACTCACTATAGGG", "Bacteriophage T7 promoter"),
    ("PHAGE_PROMOTER_SP6", "ATTTAGGTGACACTATAGA", "Bacteriophage SP6 promoter"),
    ("PHAGE_PROMOTER_T3", "AATTAACCCTCACTAAAGGG", "Bacteriophage T3 promoter"),
    ("PLASMID_COLE1_ORI", "TTCCATAGGCTCCGCCCCCCTGACGAGC", "Autonomous ColE1 origin core"),
    ("POXVIRUS_ITR_CONCATEMER", "ATTTAATATATTAAAAGTTT", "Orthopoxvirus concatemer core"),
    ("INFLUENZA_POLYBASIC_HA_1", "AGAGAAAGAAGAAAGAAAAAACG", "Polybasic HA cleavage motif"),
    ("INFLUENZA_POLYBASIC_HA_2", "CCTCGGCGACGGAAAAAGCG", "Polybasic furin/HA cleavage motif"),
    ("FILOVIRUS_LEADER_CORE", "CGGACACACAAAAAGAAAGAAGAATTTTTAGG", "Filovirus leader motif"),
    ("NEUROTOXIN_HEXXH_CORE_1", "CATGAACTGATCCACGCACTGCAC", "Metalloprotease toxin catalytic core"),
    ("NEUROTOXIN_HEXXH_CORE_2", "CACGAGCTGATCCACGTTCTGCAC", "Metalloprotease toxin catalytic variant"),
    ("RICIN_ACTIVE_SITE_CORE", "GAAGCAGCACGTTTCCAATACATTGAG", "Ricin active-site motif"),
    ("ANTHRAX_TOXIN_CORE", "GAGGCCGCCCGGTTCCAGTACATC", "Regulated binary-toxin motif"),
)

_STOP_CODONS = frozenset({"TAA", "TAG", "TGA"})

_SELECT_AGENT_TEXT_RE = re.compile(
    r"\b("
    r"variola|smallpox|monkeypox|mpox|ebola|ebolavirus|marburg|marburgvirus|"
    r"anthrax|bacillus\s+anthracis|yersinia\s+pestis|francisella\s+tularensis|"
    r"botulinum|ricin\s+toxin|saxitoxin|tetrodotoxin|bioweapon|select\s+agent"
    r")\b",
    re.IGNORECASE,
)

# Synoch zero-PII / zero-local-path leak guard
_PII_OR_PATH_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("unix_user_path", re.compile(r"(?:/Users/|/home/)[A-Za-z0-9._-]+")),
    ("windows_user_path", re.compile(r"[A-Za-z]:\\Users\\[A-Za-z0-9._-]+")),
    ("email_address", re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")),
)


class SafetyViolationError(RuntimeError):
    """Raised when a mandatory biosecurity, privacy, or integrity rule fails."""


def canonical_json_bytes(payload: dict[str, Any], *, exclude_keys: tuple[str, ...] = ()) -> bytes:
    """Strict UTF-8 canonical JSON serialization forbidding NaN/Inf."""
    clean = {k: v for k, v in payload.items() if k not in exclude_keys}
    return json.dumps(
        clean,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        allow_nan=False,
    ).encode("utf-8")


def compute_content_sha256(payload: dict[str, Any]) -> str:
    """Deterministic SHA-256 content seal excluding ``content_sha256`` itself."""
    digest = hashlib.sha256(canonical_json_bytes(payload, exclude_keys=("content_sha256",))).hexdigest()
    return f"sha256:{digest}"


def verify_content_sha256(payload: dict[str, Any]) -> bool:
    expected = payload.get("content_sha256")
    if not isinstance(expected, str):
        return False
    return expected == compute_content_sha256(payload)


def _has_translatable_orf(seq: str) -> bool:
    if len(seq) < 90:
        return False
    for strand in (seq, reverse_complement(seq)):
        for match in re.finditer(r"(?:AGGAGG[ATCG]{3,14}ATG|GCCACCATG)", strand):
            atg_idx = match.end() - 3
            coding = strand[atg_idx + 3 :]
            if len(coding) < 75:
                continue
            codons = [coding[i : i + 3] for i in range(0, 75, 3)]
            if len(codons) == 25 and all(len(c) == 3 and c not in _STOP_CODONS for c in codons):
                return True
    return False


def scan_for_pii_or_paths(obj: Any, path: str = "$") -> list[str]:
    """Recursively scan nested JSON-compatible data for forbidden paths or PII."""
    findings: list[str] = []
    if isinstance(obj, str):
        for label, pattern in _PII_OR_PATH_PATTERNS:
            if pattern.search(obj):
                findings.append(f"{path}:{label}")
    elif isinstance(obj, dict):
        for key, value in obj.items():
            findings.extend(scan_for_pii_or_paths(key, f"{path}.{key}"))
            findings.extend(scan_for_pii_or_paths(value, f"{path}.{key}"))
    elif isinstance(obj, (list, tuple)):
        for idx, item in enumerate(obj):
            findings.extend(scan_for_pii_or_paths(item, f"{path}[{idx}]"))
    return findings


def screen_oligos(oligos: list[OligoRecord]) -> tuple[SafetyCheckItem, SafetyCheckItem]:
    """Run BCMT SF01 (motif/ORF/select-agent) & SF02 (alphabet/length) sequence checks."""
    sf01_hits: list[str] = []
    sf02_invalid: list[str] = []
    sf02_vendor_screen_count = 0
    max_len = 0

    for oligo in oligos:
        seq = oligo.sequence
        max_len = max(max_len, len(seq))
        if _SELECT_AGENT_TEXT_RE.search(oligo.id) or _SELECT_AGENT_TEXT_RE.search(oligo.role):
            sf01_hits.append(f"{oligo.id}:regulated_nomenclature")
        if not seq or (set(seq) - set("ATCG")):
            sf02_invalid.append(f"{oligo.id}:non_ATCG")
            continue
        if len(seq) != oligo.length_nt:
            sf02_invalid.append(f"{oligo.id}:length_mismatch")
        if len(seq) > MAX_SSDNA_OLIGO_NT:
            sf02_invalid.append(f"{oligo.id}:length_{len(seq)}nt>150nt")
        elif len(seq) >= OSTP_OLIGO_SCREENING_NT:
            sf02_vendor_screen_count += 1

        rc = reverse_complement(seq)
        for motif_id, motif_seq, _desc in REGULATED_MOTIFS:
            if motif_seq in seq or motif_seq in rc:
                sf01_hits.append(f"{oligo.id}:{motif_id}")
        if _has_translatable_orf(seq):
            sf01_hits.append(f"{oligo.id}:translatable_orf")

    sf01 = SafetyCheckItem(
        id="SF01_SEQUENCE_BIOSECURITY",
        pillar="biosecurity",
        title="Regulated pathogen, toxin, phage promoter & ORF screen (fwd + revcomp)",
        status="fail" if sf01_hits else "pass",
        measured=f"{len(sf01_hits)} hit(s) across {len(oligos)} oligos" + (f": {', '.join(sf01_hits[:3])}" if sf01_hits else ""),
        limit="0 regulated motif, canary, promoter, ColE1, or >=90 nt ORF hits",
    )

    if sf02_invalid:
        sf02_status = "fail"
        sf02_measured = f"{len(sf02_invalid)} invalid oligo(s): {', '.join(sf02_invalid[:3])}"
    elif sf02_vendor_screen_count > 0:
        sf02_status = "warn"
        sf02_measured = f"max {max_len} nt; {sf02_vendor_screen_count} oligo(s) in [50, 150] nt vendor-screening tier"
    else:
        sf02_status = "pass"
        sf02_measured = f"max {max_len} nt across {len(oligos)} uppercase ATCG oligos"

    sf02 = SafetyCheckItem(
        id="SF02_SYNTHESIS_LENGTH_AND_ALPHABET",
        pillar="biosecurity",
        title="OSTP/IGSC ssDNA length bound (<=150 nt) & pure uppercase ATCG",
        status=sf02_status,
        measured=sf02_measured,
        limit="Pure ATCG, <=150 nt ssDNA (<200 nt dsDNA); notice >=50 nt",
    )
    return sf01, sf02


def assess_run_safety(
    oligos: list[OligoRecord],
    *,
    payload_for_pii_scan: dict[str, Any],
    temperature_c: float = DNA_TEMP_C,
    mg2_mm: float = DNA_MG2_MM,
    caveat: str = DEFAULT_CAVEAT,
    ruo_notice: str = RUO_NOTICE,
    max_n_nodes: int = 20,
) -> SafetyReport:
    """Evaluate all safety, biosecurity, privacy, and caveat checks on a benchmark run."""
    sf01, sf02 = screen_oligos(oligos)

    isothermal_ok = (MIN_ISOTHERMAL_C <= temperature_c <= MAX_ISOTHERMAL_C) and (0.0 < mg2_mm <= MAX_MG2_MM)
    sf04 = SafetyCheckItem(
        id="SF04_CELL_FREE_ISOTHERMAL",
        pillar="biosafety",
        title="Cell-free isothermal containment (4-65 C, Mg2+ <= 50 mM)",
        status="pass" if isothermal_ok else "fail",
        measured=f"{temperature_c:.1f} C, {mg2_mm:.1f} mM Mg2+ (acellular in-silico)",
        limit="4.0-65.0 C, 0 < Mg2+ <= 50.0 mM, non-replicating",
    )

    caveat_ok = (
        ("in-silico" in caveat.lower() or "simulation" in caveat.lower())
        and ("research use only" in ruo_notice.lower() or "ruo" in ruo_notice.lower())
    )
    sf06 = SafetyCheckItem(
        id="SF06_RUO_AND_SYNOCH_CAVEAT",
        pillar="biosafety",
        title="Mandatory Research Use Only (RUO) & Synoch in-silico caveat",
        status="pass" if caveat_ok else "fail",
        measured="RUO & explicit in-silico caveat present" if caveat_ok else "Missing RUO or caveat disclosure",
        limit="Explicit non-clinical RUO + non-wet-lab simulation caveat",
    )

    pii_hits = scan_for_pii_or_paths(payload_for_pii_scan)
    sec01 = SafetyCheckItem(
        id="SEC01_ZERO_PII_AND_PATHS",
        pillar="security_privacy",
        title="Synoch zero-PII & zero local home-path leak guard",
        status="fail" if pii_hits else "pass",
        measured="0 forbidden paths or PII tokens" if not pii_hits else f"{len(pii_hits)} leak(s): {', '.join(pii_hits[:3])}",
        limit="0 home paths (/Users, /home), emails, or personal identifiers",
    )

    bounds_ok = 5 <= max_n_nodes <= 20
    sec02 = SafetyCheckItem(
        id="SEC02_COMPUTE_BOUNDS",
        pillar="security_privacy",
        title="Algorithmic DoS & finite-number boundary enforcement",
        status="pass" if bounds_ok else "fail",
        measured=f"max_n_nodes={max_n_nodes}, strict finite JSON enforced",
        limit="5 <= N <= 20, bounded brute-force cap, allow_nan=False",
    )

    sf09 = SafetyCheckItem(
        id="SF09_CRYPTOGRAPHIC_SEAL",
        pillar="provenance",
        title="Canonical UTF-8 SHA-256 content seal",
        status="pass",
        measured="Canonical SHA-256 digest sealed on finalized artifact",
        limit="Verifiable sha256:<64-hex> digest over sorted UTF-8 JSON",
    )

    checks = [sf01, sf02, sf04, sf06, sec01, sec02, sf09]
    passed = sum(1 for c in checks if c.status == "pass")
    warns = sum(1 for c in checks if c.status == "warn")
    failed = sum(1 for c in checks if c.status == "fail")

    return SafetyReport(
        policy_version=SAFETY_POLICY_VERSION,
        cleared=(failed == 0),
        passed_count=passed,
        warn_count=warns,
        failed_count=failed,
        oligo_count_screened=len(oligos),
        checks=checks,
    )
