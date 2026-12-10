/** Indian Rupee & Asia/Kolkata IST formatting utilities. */

export function formatINR(
  value: number | null | undefined,
  options?: { decimals?: number; signed?: boolean }
): string {
  if (value === null || value === undefined || Number.isNaN(value)) return "Unavailable";
  const decimals = options?.decimals ?? 2;
  const abs = Math.abs(value);
  const formatted = abs.toLocaleString("en-IN", {
    minimumFractionDigits: decimals,
    maximumFractionDigits: decimals,
  });
  if (options?.signed) {
    const sign = value > 0 ? "+" : value < 0 ? "-" : "";
    return `${sign}₹${formatted}`;
  }
  return `${value < 0 ? "-" : ""}₹${formatted}`;
}

export function formatINRCompact(value: number | null | undefined): string {
  if (value === null || value === undefined || Number.isNaN(value)) return "Unavailable";
  const abs = Math.abs(value);
  const sign = value < 0 ? "-" : "";
  if (abs >= 1e7) {
    return `${sign}₹${(abs / 1e7).toFixed(2)} Cr`;
  }
  if (abs >= 1e5) {
    return `${sign}₹${(abs / 1e5).toFixed(2)} lakh`;
  }
  return formatINR(value, { decimals: 0 });
}

export function formatIstTimestamp(
  value: string | null | undefined,
  fallback = "Time unavailable"
): string {
  if (!value || !value.trim()) return fallback;
  const trimmed = value.trim();
  if (/^\d{4}-\d{2}-\d{2}$/.test(trimmed)) {
    return `${trimmed} (time unavailable)`;
  }
  const date = new Date(trimmed);
  if (Number.isNaN(date.getTime())) return trimmed;
  return (
    new Intl.DateTimeFormat("en-IN", {
      timeZone: "Asia/Kolkata",
      day: "2-digit",
      month: "short",
      year: "numeric",
      hour: "2-digit",
      minute: "2-digit",
      hour12: false,
    }).format(date) + " IST"
  );
}

export function formatIST(isoString: string | null | undefined): string {
  if (!isoString) return "—";
  const date = new Date(isoString);
  if (Number.isNaN(date.getTime())) return isoString;
  return (
    new Intl.DateTimeFormat("en-IN", {
      timeZone: "Asia/Kolkata",
      day: "2-digit",
      month: "short",
      year: "numeric",
      hour: "2-digit",
      minute: "2-digit",
      hour12: false,
    }).format(date) + " IST"
  );
}

export function formatISTTimeOnly(isoString: string | null | undefined): string {
  if (!isoString) return "IST";
  const date = new Date(isoString);
  if (Number.isNaN(date.getTime())) return "IST";
  return (
    new Intl.DateTimeFormat("en-IN", {
      timeZone: "Asia/Kolkata",
      hour: "2-digit",
      minute: "2-digit",
      hour12: false,
    }).format(date) + " IST"
  );
}
