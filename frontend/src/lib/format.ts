/** Scientific SI formatters and provenance badge helpers for Biocompulate Studio. */
import type { ProvenanceTag } from '../types/biocompulate';

export function fmtSci(value: number | null | undefined, digits = 2): string {
  if (value === null || value === undefined || !Number.isFinite(value)) return 'Unmeasured';
  if (value === 0) return '0';
  const abs = Math.abs(value);
  if (abs >= 1e-2 && abs < 1e4) {
    const rounded = Number(value.toPrecision(Math.max(3, digits + 1)));
    return String(rounded);
  }
  return value.toExponential(digits);
}

export function fmtEnergy(joules: number | null | undefined): string {
  if (joules === null || joules === undefined || !Number.isFinite(joules)) return 'Unmeasured';
  if (joules === 0) return '0 J';
  const abs = Math.abs(joules);
  if (abs < 1e-18) return `${(joules * 1e21).toFixed(2)} zJ`;
  if (abs < 1e-15) return `${(joules * 1e18).toFixed(2)} aJ`;
  if (abs < 1e-12) return `${(joules * 1e15).toFixed(2)} fJ`;
  if (abs < 1e-9) return `${(joules * 1e12).toFixed(2)} pJ`;
  if (abs < 1e-6) return `${(joules * 1e9).toFixed(2)} nJ`;
  if (abs < 1e-3) return `${(joules * 1e6).toFixed(2)} µJ`;
  if (abs < 1) return `${(joules * 1e3).toFixed(2)} mJ`;
  if (abs < 1e3) return `${joules.toFixed(2)} J`;
  if (abs < 1e6) return `${(joules / 1e3).toFixed(2)} kJ`;
  return `${joules.toExponential(2)} J`;
}

export function fmtTime(seconds: number | null | undefined): string {
  if (seconds === null || seconds === undefined || !Number.isFinite(seconds)) return 'Unmeasured';
  const abs = Math.abs(seconds);
  if (abs < 1e-9) return `${(seconds * 1e12).toFixed(2)} ps`;
  if (abs < 1e-6) return `${(seconds * 1e9).toFixed(2)} ns`;
  if (abs < 1e-3) return `${(seconds * 1e6).toFixed(2)} µs`;
  if (abs < 1) return `${(seconds * 1e3).toFixed(2)} ms`;
  if (abs < 120) return `${seconds.toFixed(2)} s`;
  if (abs < 7200) return `${(seconds / 60).toFixed(1)} min`;
  return `${(seconds / 3600).toFixed(2)} h`;
}

export function fmtMassGrams(grams: number | null | undefined): string {
  if (grams === null || grams === undefined || !Number.isFinite(grams)) return 'Unmeasured';
  const abs = Math.abs(grams);
  if (abs < 1e-9) return `${(grams * 1e12).toFixed(2)} pg`;
  if (abs < 1e-6) return `${(grams * 1e9).toFixed(2)} ng`;
  if (abs < 1e-3) return `${(grams * 1e6).toFixed(2)} µg`;
  if (abs < 1) return `${(grams * 1e3).toFixed(2)} mg`;
  if (abs < 1e3) return `${grams.toFixed(2)} g`;
  if (abs < 1e6) return `${(grams / 1e3).toFixed(2)} kg`;
  const earthMasses = grams / 5.9722e27;
  if (earthMasses >= 0.01) return `${earthMasses.toExponential(2)} M⊕`;
  return `${(grams / 1e6).toExponential(2)} t`;
}

export function fmtPercent(fraction: number | null | undefined): string {
  if (fraction === null || fraction === undefined || !Number.isFinite(fraction)) return 'Unmeasured';
  return `${(fraction * 100).toFixed(2)}%`;
}

export function provenanceLabel(tag: ProvenanceTag): string {
  switch (tag) {
    case 'simulated':
      return 'Simulated';
    case 'measured_host':
      return 'Measured (Host)';
    case 'analytical':
      return 'Analytical';
    case 'cited_literature':
      return 'Cited Est.';
    case 'unmeasured':
      return 'Unmeasured';
  }
}

export function provenanceClass(tag: ProvenanceTag): string {
  switch (tag) {
    case 'measured_host':
      return 'bc-pill bc-pill--ok';
    case 'simulated':
      return 'bc-pill bc-pill--si';
    case 'analytical':
      return 'bc-pill bc-pill--bio';
    case 'cited_literature':
      return 'bc-pill bc-pill--warn';
    case 'unmeasured':
      return 'bc-pill bc-pill--bad';
  }
}

export function downloadTextFile(filename: string, content: string, mime = 'text/plain;charset=utf-8'): void {
  const wk = (window as unknown as {
    webkit?: { messageHandlers?: { biocompNative?: { postMessage: (msg: unknown) => void } } };
  }).webkit;
  if (wk?.messageHandlers?.biocompNative) {
    wk.messageHandlers.biocompNative.postMessage({ type: 'saveFile', filename, content, mime });
    return;
  }
  const blob = new Blob([content], { type: mime });
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  URL.revokeObjectURL(url);
}
