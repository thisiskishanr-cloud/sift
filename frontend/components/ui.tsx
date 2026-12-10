import React from "react";
import Link from "next/link";
import { AlertTriangle, CheckCircle2, HelpCircle, Info, ShieldAlert, XCircle } from "lucide-react";

export function Card({
  children,
  className = "",
}: {
  children?: React.ReactNode;
  className?: string;
}) {
  return (
    <div className={`liquid-glass rounded-[28px] border border-[#8EB69B]/20 p-5 sm:p-6 ${className}`}>
      {children}
    </div>
  );
}

export function PageHeader({
  title,
  subtitle,
  actions,
}: {
  title: string;
  subtitle: string;
  actions?: React.ReactNode;
}) {
  const navLinks = [
    { href: "/", label: "Overview" },
    { href: "/ai-intelligence", label: "AI Research" },
    { href: "/debate", label: "Debate" },
    { href: "/evidence", label: "Evidence" },
    { href: "/threats", label: "Threats" },
    { href: "/forecasts", label: "Forecasts" },
    { href: "/portfolio", label: "Portfolio" },
    { href: "/shock-lab", label: "Shock Lab" },
  ];

  return (
    <div className="mb-8">
      <nav
        aria-label="Quick navigation"
        className="mb-5 flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-[#8EB69B]/20 bg-[#0B2B26]/80 px-4 py-2.5"
      >
        <div className="flex flex-wrap items-center gap-2">
          {navLinks.map((item) => (
            <Link
              key={item.href}
              href={item.href}
              className="rounded-full px-3 py-1 text-xs font-medium text-[#DAF1DE] hover:bg-[#163832] transition-colors"
            >
              {item.label}
            </Link>
          ))}
        </div>
        <span className="font-mono text-[11px] text-[#8EB69B]">
          Educational &amp; paper-trading use only · Not investment advice
        </span>
      </nav>
      <div className="flex flex-col gap-4 md:flex-row md:items-end md:justify-between">
        <div className="min-w-0">
          <h1 className="text-3xl font-bold tracking-[-0.75px] text-[#DAF1DE] sm:text-[44px] sm:leading-[1.18]">
            {title}
          </h1>
          <p className="mt-2 text-sm leading-6 text-[#8EB69B] sm:text-[15px]">{subtitle}</p>
        </div>
        {actions && <div className="flex shrink-0 flex-wrap items-center gap-2">{actions}</div>}
      </div>
    </div>
  );
}

export function StatCard({
  label,
  value,
  hint,
  tone = "neutral",
}: {
  label: string;
  value: string | number;
  hint?: string;
  tone?: "neutral" | "positive" | "negative" | "warning";
}) {
  const toneColor =
    tone === "positive"
      ? "text-[#4ADE80]"
      : tone === "negative"
        ? "text-[#F87171]"
        : tone === "warning"
          ? "text-[#FBBF24]"
          : "text-[#DAF1DE]";

  return (
    <article className="liquid-glass flex h-full flex-col justify-between gap-3 rounded-[28px] border border-[#8EB69B]/20 p-5 sm:p-6">
      <div className="text-sm font-medium text-[#8EB69B]">{label}</div>
      <div className={`text-3xl font-bold tabular-nums sm:text-[36px] ${toneColor}`}>{value}</div>
      {hint && <div className="text-xs leading-5 text-[#8EB69B]">{hint}</div>}
    </article>
  );
}

/**
 * Accessible status badge that always pairs an icon with explicit text (never color alone).
 */
export function StatusBadge({
  status,
  label,
}: {
  status: "positive" | "negative" | "warning" | "info" | "neutral";
  label: string;
}) {
  const styles = {
    positive: "border-[#4ADE80]/35 bg-[#4ADE80]/10 text-[#4ADE80]",
    negative: "border-[#F87171]/35 bg-[#F87171]/10 text-[#F87171]",
    warning: "border-[#FBBF24]/35 bg-[#FBBF24]/10 text-[#FBBF24]",
    info: "border-[#8EB69B]/35 bg-[#8EB69B]/10 text-[#DAF1DE]",
    neutral: "border-[#8EB69B]/20 bg-[#0B2B26] text-[#8EB69B]",
  }[status];

  const Icon = {
    positive: CheckCircle2,
    negative: XCircle,
    warning: AlertTriangle,
    info: Info,
    neutral: HelpCircle,
  }[status];

  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-full border px-3 py-1 text-xs font-medium ${styles}`}
    >
      <Icon className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
      <span>{label}</span>
    </span>
  );
}

export function EmptyState({
  title,
  description,
  action,
}: {
  title: string;
  description: string;
  action?: React.ReactNode;
}) {
  return (
    <Card className="flex min-h-56 flex-col items-center justify-center text-center">
      <ShieldAlert className="mb-3 h-8 w-8 text-[#8EB69B]" aria-hidden="true" />
      <h2 className="text-lg font-semibold text-[#DAF1DE]">{title}</h2>
      <p className="mt-2 max-w-md text-sm leading-6 text-[#8EB69B]">{description}</p>
      {action && <div className="mt-4">{action}</div>}
    </Card>
  );
}

export function ErrorBanner({ message }: { message: string }) {
  return (
    <div
      role="alert"
      className="mb-4 flex items-center gap-2 rounded-2xl border border-[#F87171]/35 bg-[#F87171]/10 px-4 py-3 text-sm text-[#F87171]"
    >
      <XCircle className="h-4 w-4 shrink-0" aria-hidden="true" />
      <span>{message}</span>
    </div>
  );
}
