import { useState, useEffect, useCallback } from "react";
import { adminPipelineApi } from "@/api/endpoints";
import type { Stage1Post } from "@/api/types";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";

interface FilterResultsProps {
  runId: string;
}

type FilterMode = "all" | "passed" | "rejected";

const PAGE_SIZE = 50;

export function FilterResults({ runId }: FilterResultsProps) {
  const [mode, setMode] = useState<FilterMode>("all");
  const [posts, setPosts] = useState<Stage1Post[]>([]);
  const [loading, setLoading] = useState(true);
  const [hasMore, setHasMore] = useState(false);
  const [offset, setOffset] = useState(0);

  const fetchPosts = useCallback(
    async (newOffset: number, append = false) => {
      setLoading(true);
      try {
        const params: { passed?: boolean; offset: number; limit: number } = {
          offset: newOffset,
          limit: PAGE_SIZE,
        };
        if (mode === "passed") params.passed = true;
        if (mode === "rejected") params.passed = false;

        const res = await adminPipelineApi.getStage1Posts(runId, params);
        const data = res.data;
        setPosts((prev) => (append ? [...prev, ...data] : data));
        setHasMore(data.length === PAGE_SIZE);
        setOffset(newOffset + data.length);
      } catch {
        // Error handling - keep existing state
      } finally {
        setLoading(false);
      }
    },
    [runId, mode]
  );

  useEffect(() => {
    setPosts([]);
    setOffset(0);
    fetchPosts(0);
  }, [fetchPosts]);

  const handleLoadMore = () => {
    fetchPosts(offset, true);
  };

  const filterButtons: { label: string; value: FilterMode }[] = [
    { label: "All", value: "all" },
    { label: "Passed", value: "passed" },
    { label: "Rejected", value: "rejected" },
  ];

  return (
    <div className="space-y-4">
      {/* Filter toggles */}
      <div className="flex gap-1">
        {filterButtons.map((btn) => (
          <Button
            key={btn.value}
            variant={mode === btn.value ? "default" : "outline"}
            size="sm"
            onClick={() => setMode(btn.value)}
          >
            {btn.label}
          </Button>
        ))}
      </div>

      {/* Results */}
      {loading && posts.length === 0 ? (
        <div className="space-y-2">
          {[1, 2, 3, 4, 5].map((i) => (
            <Skeleton key={i} className="h-10 rounded-lg" />
          ))}
        </div>
      ) : posts.length === 0 ? (
        <p className="text-sm text-muted-foreground italic">No posts found.</p>
      ) : (
        <>
          {/* Header */}
          <div className="grid grid-cols-[1fr_80px_60px_100px_70px] gap-2 px-3 py-1.5 text-xs font-medium text-muted-foreground border-b">
            <span>Title</span>
            <span>Source</span>
            <span className="text-right">Score</span>
            <span>Pain Type</span>
            <span className="text-center">Status</span>
          </div>

          {/* Rows */}
          <div className="space-y-0.5">
            {posts.map((post, idx) => (
              <div
                key={`${post.source_id}-${idx}`}
                className="grid grid-cols-[1fr_80px_60px_100px_70px] gap-2 px-3 py-2 text-sm rounded-lg hover:bg-accent/50 items-center"
              >
                <span className="truncate" title={post.title}>
                  {post.url ? (
                    <a
                      href={post.url}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="hover:underline text-foreground"
                    >
                      {post.title}
                    </a>
                  ) : (
                    post.title
                  )}
                </span>
                <Badge variant="outline" className="text-xs justify-center">
                  {post.source}
                </Badge>
                <span className="text-right font-mono text-xs">
                  {post.stage1_score !== null ? post.stage1_score.toFixed(1) : "-"}
                </span>
                <span className="text-xs text-muted-foreground truncate">
                  {post.stage1_pain_type || "-"}
                </span>
                <div className="flex justify-center">
                  {post.stage1_passed ? (
                    <Badge className="bg-green-500/15 text-green-700 dark:text-green-400 text-xs">
                      Pass
                    </Badge>
                  ) : (
                    <Badge className="bg-red-500/15 text-red-700 dark:text-red-400 text-xs">
                      Reject
                    </Badge>
                  )}
                </div>
              </div>
            ))}
          </div>

          {/* Load more */}
          {hasMore && (
            <div className="flex justify-center pt-2">
              <Button variant="outline" size="sm" onClick={handleLoadMore} disabled={loading}>
                {loading ? "Loading..." : "Load More"}
              </Button>
            </div>
          )}
        </>
      )}
    </div>
  );
}
