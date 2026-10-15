import { useSyncExternalStore } from "react";

// Heights are stored in whole centimetres; the unit only affects how this
// viewer enters and reads them, so the preference lives in localStorage.

export type HeightUnit = "cm" | "ftin";

const STORAGE_KEY = "heightUnit";
const CM_PER_INCH = 2.54;

function readUnit(): HeightUnit {
  try {
    return localStorage.getItem(STORAGE_KEY) === "ftin" ? "ftin" : "cm";
  } catch {
    return "cm";
  }
}

let unit: HeightUnit = readUnit();
const listeners = new Set<() => void>();

export function setHeightUnit(next: HeightUnit) {
  unit = next;
  try {
    localStorage.setItem(STORAGE_KEY, next);
  } catch {
    // Preference just won't survive a reload.
  }
  listeners.forEach((l) => l());
}

export function useHeightUnit(): HeightUnit {
  return useSyncExternalStore(
    (listener) => {
      listeners.add(listener);
      return () => listeners.delete(listener);
    },
    () => unit,
  );
}

export function cmToFeetInches(cm: number): { feet: number; inches: number } {
  const total = Math.round(cm / CM_PER_INCH);
  return { feet: Math.floor(total / 12), inches: total % 12 };
}

export function feetInchesToCm(feet: number, inches: number): number {
  return Math.round((feet * 12 + inches) * CM_PER_INCH);
}

export function formatHeight(cm: number, unit: HeightUnit): string {
  if (unit === "cm") return `${cm} cm`;
  const { feet, inches } = cmToFeetInches(cm);
  return `${feet}′ ${inches}″`;
}
