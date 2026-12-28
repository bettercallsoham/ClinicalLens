import { clsx, type ClassValue } from "clsx";
import { twMerge } from "tailwind-merge";

export function cn(...inputs: ClassValue[]) {
  return twMerge(clsx(inputs));
}

export const number = new Intl.NumberFormat("en-US");

export function formatNumber(value: number | null) {
  return value === null ? "—" : number.format(value);
}
