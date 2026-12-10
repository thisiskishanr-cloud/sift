"use client";

import React, { useCallback, useEffect, useMemo, useState } from "react";
import { api, FeedItem, NewsArticle } from "@/lib/api";
import { formatIST } from "@/lib/format";
import { StitchShell } from "@/components/StitchShell";

type FilterTab = "All" | "Positive" | "Negative" | "Neutral" | "Company News" | "Economic News";

export default function NewsPage() {
  const [filter, setFilter] = useState<FilterTab>("All");
  const [search, setSearch] = useState("");
  const [articles, setArticles] = useState<NewsArticle[]>([]);
  const [feeds, setFeeds] = useState<FeedItem[]>([]);
  const [syncing, setSyncing] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      setError(null);
      const [newsRes, feedRes] = await Promise.all([
        api.news(undefined, true, 50).catch(() => ({ articles: [] })),
        api.shockFeedList().catch(() => ({ feed_items: [] })),
      ]);
      setArticles(newsRes.articles);
      setFeeds(feedRes.feed_items);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Failed to load news coverage.");
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  const handleSyncNews = async () => {
    try {
      setSyncing(true);
      setError(null);
      const compRes = await api.companies();
      const target =
        compRes.companies.find((c) => c.last_researched_at)?.company_id ||
        compRes.companies[0]?.company_id;
      if (!target) {
        setError("Load a dataset or sync Indian stocks before syncing news.");
        return;
      }
      try {
        await api.syncNews(target);
      } catch {
        // Fallback to Yahoo Finance ticker news when GDELT is rate-limited/unreachable
        await api.syncYfinance([target]);
      }
      await load();
    } catch (e) {
      setError(e instanceof Error ? e.message : "News provider sync failed.");
    } finally {
      setSyncing(false);
    }
  };

  const normalizedItems = useMemo(() => {
    const mappedArticles = articles.map((a) => ({
      id: a.article_id,
      headline: a.headline,
      excerpt: a.content_excerpt || "Provider metadata only (publisher body not copied).",
      publisher: a.publisher || a.provider_name,
      company: a.company_id || "MARKET",
      timestamp: a.published_at || a.provider_seen_at || a.retrieved_at,
      sentiment: a.sentiment_label?.toLowerCase() || "neutral",
      category: a.company_id ? "Company News" : "Economic News",
      url: a.canonical_url,
      isFixture: Boolean(a.is_fixture),
      verification: a.verification_state,
    }));

    const mappedFeeds = feeds.map((f) => ({
      id: f.feed_id,
      headline: f.headline,
      excerpt: f.content,
      publisher: f.source_identifier,
      company: f.company_id || "MARKET",
      timestamp: f.timestamp,
      sentiment: f.injection_detected ? "negative" : "neutral",
      category: f.category === "macro_rate" ? "Economic News" : "Company News",
      url: "",
      isFixture: Boolean(f.is_fixture),
      verification: f.trust_status,
    }));

    const combined = [...mappedArticles, ...mappedFeeds];

    return combined.filter((item) => {
      if (search.trim()) {
        const q = search.toLowerCase();
        if (
          !item.headline.toLowerCase().includes(q) &&
          !item.company.toLowerCase().includes(q) &&
          !item.publisher.toLowerCase().includes(q)
        ) {
          return false;
        }
      }
      if (filter === "Positive") return item.sentiment.includes("pos");
      if (filter === "Negative") return item.sentiment.includes("neg");
      if (filter === "Neutral") return item.sentiment.includes("neu");
      if (filter === "Company News") return item.category === "Company News";
      if (filter === "Economic News") return item.category === "Economic News";
      return true;
    });
  }, [articles, feeds, filter, search]);

  const featured = normalizedItems[0] || null;
  const rest = normalizedItems.slice(1);

  return (
    <StitchShell
      title="News"
      subtitle="AI-ANALYSED MARKET COVERAGE • ASIA/KOLKATA (IST)"
      headerRight={
        <div className="flex flex-wrap items-center gap-2">
          <input
            type="search"
            aria-label="Search news"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Search headlines..."
            className="px-3.5 py-1.5 rounded-full bg-surface-dark border border-divider font-body text-body-sm text-pure-white placeholder:text-text-secondary"
          />
          <button
            type="button"
            onClick={handleSyncNews}
            disabled={syncing}
            className="px-3.5 py-1.5 rounded-button bg-primary text-on-primary font-label text-label-sm hover:bg-pure-white disabled:opacity-50"
          >
            {syncing ? "Syncing..." : "Sync News"}
          </button>
          <div className="flex flex-wrap items-center gap-1 p-1 rounded-button bg-surface-charcoal border border-divider">
            {(["All", "Positive", "Negative", "Neutral", "Company News", "Economic News"] as const).map(
              (tab) => (
                <button
                  key={tab}
                  type="button"
                  onClick={() => setFilter(tab)}
                  className={
                    filter === tab
                      ? "px-3 py-1.5 rounded-label bg-surface-highlight text-on-surface-highlight font-label text-label-sm"
                      : "px-3 py-1.5 rounded-label text-text-secondary hover:text-pure-white font-label text-label-sm"
                  }
                >
                  {tab}
                </button>
              )
            )}
          </div>
        </div>
      }
    >
      {error && (
        <div role="alert" className="rounded-card bg-surface-charcoal border border-border p-4 text-body-sm text-pure-white">
          {error}
        </div>
      )}

      {featured ? (
        <>
          {/* Large Featured Article Panel */}
          <article className="rounded-container bg-surface-raised text-on-surface-raised p-6 md:p-7 border border-pure-white/30 flex flex-col lg:flex-row lg:items-center justify-between gap-6">
            <div className="flex flex-col gap-3 max-w-3xl">
              <div className="flex flex-wrap items-center gap-2.5">
                <span className="px-2.5 py-1 rounded-label bg-surface text-pure-white font-mono text-mono-sm uppercase">
                  FEATURED • AI SENTIMENT: {featured.sentiment}
                </span>
                <span className="font-mono text-mono-sm text-text-muted-light">
                  {featured.category.toUpperCase()} • {formatIST(featured.timestamp)}
                </span>
              </div>
              <h2 className="font-headline text-headline-lg text-on-surface-raised">
                {featured.headline}
              </h2>
              <p className="font-body text-body-md text-text-muted-light">
                {featured.excerpt}
              </p>
              <div className="flex flex-wrap items-center gap-4 pt-1 font-mono text-mono-sm text-text-muted-light">
                <span>Original Source: {featured.publisher}</span>
                <span>Related: {featured.company}</span>
                <span>Verification: {featured.verification.toUpperCase()}</span>
                {featured.isFixture && <span>[SYNTHETIC FIXTURE]</span>}
              </div>
            </div>

            {featured.url ? (
              <a
                href={featured.url}
                target="_blank"
                rel="noopener noreferrer"
                className="inline-flex items-center gap-2 px-5 py-3 rounded-button bg-surface text-pure-white font-label text-label-lg hover:bg-surface-charcoal shrink-0 self-start lg:self-center"
              >
                <span>Read Original Source</span>
                <span className="material-symbols-outlined text-[18px]" aria-hidden="true">
                  open_in_new
                </span>
              </a>
            ) : (
              <span className="px-4 py-2 rounded-button bg-surface text-pure-white font-mono text-mono-sm shrink-0">
                INGESTED FEED RECORD
              </span>
            )}
          </article>

          {/* Smaller News Cards Grid */}
          <section
            aria-label="Market News Feed"
            className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-4 md:gap-5 items-stretch"
          >
            {rest.map((item) => (
              <article
                key={item.id}
                className="rounded-card bg-surface-charcoal border border-divider p-5 flex flex-col justify-between gap-4"
              >
                <div className="flex flex-col gap-2.5">
                  <div className="flex items-center justify-between gap-2">
                    <span className="px-2.5 py-1 rounded-label bg-surface-dark border border-divider font-mono text-mono-sm text-pure-white uppercase">
                      {item.sentiment}
                    </span>
                    <span className="font-mono text-mono-sm text-text-secondary">
                      {formatIST(item.timestamp)}
                    </span>
                  </div>
                  <h3 className="font-title text-title-md text-pure-white">{item.headline}</h3>
                  <p className="font-body text-body-sm text-text-secondary line-clamp-3">
                    {item.excerpt}
                  </p>
                </div>
                <footer className="pt-3 border-t border-divider flex items-center justify-between font-mono text-mono-sm text-text-secondary">
                  <span>
                    {item.publisher} • {item.company}
                  </span>
                  {item.url ? (
                    <a
                      href={item.url}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="text-pure-white hover:underline"
                    >
                      Source →
                    </a>
                  ) : (
                    <span>{item.verification.toUpperCase()}</span>
                  )}
                </footer>
              </article>
            ))}
          </section>
        </>
      ) : (
        <section className="rounded-container bg-surface-charcoal border border-divider p-8 text-center">
          <h2 className="font-headline text-title-md text-pure-white">No news items available</h2>
          <p className="font-body text-body-sm text-text-secondary mt-1">
            Sync GDELT company news or load synthetic fixtures to populate market coverage.
          </p>
        </section>
      )}
    </StitchShell>
  );
}
