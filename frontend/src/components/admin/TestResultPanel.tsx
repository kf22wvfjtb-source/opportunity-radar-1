import { useState } from "react";
import { useTranslation } from "react-i18next";
import type { TestResult } from "@/api/types";
import { Badge } from "@/components/ui/badge";
import { ChevronRight, ChevronDown, ExternalLink } from "lucide-react";

interface Props {
  result: TestResult;
}

export function TestResultPanel({ result }: Props) {
  const { t } = useTranslation();
  const [expanded, setExpanded] = useState(false);

  return (
    <div className="border rounded p-3 bg-muted/20 space-y-2">
      {/* Summary */}
      <div className="flex items-center gap-2 text-sm">
        <Badge variant={result.status === "success" ? "default" : "destructive"}>
          {result.status === "success" ? t("admin.success") : t("admin.error")}
        </Badge>
        <span>{result.post_count} {t("admin.posts")}</span>
        <span className="text-muted-foreground">&middot;</span>
        <span className="text-muted-foreground">
          {t("admin.duration", { ms: result.duration_ms })}
        </span>
      </div>

      {result.error && (
        <p className="text-xs text-destructive">{result.error}</p>
      )}

      {/* Collapsible post list */}
      {result.posts.length > 0 && (
        <div>
          <button
            onClick={() => setExpanded(!expanded)}
            className="flex items-center gap-1 text-sm text-muted-foreground hover:text-foreground transition-colors"
          >
            {expanded ? <ChevronDown className="size-4" /> : <ChevronRight className="size-4" />}
            {t("admin.viewPosts", { count: result.posts.length })}
          </button>

          {expanded && (
            <div className="mt-2 max-h-96 overflow-y-auto space-y-1 text-xs">
              {result.posts.map((post, i) => (
                <div key={post.source_id || i} className="flex items-start gap-2 py-1">
                  <span className="text-muted-foreground w-6 shrink-0 text-right">{i + 1}.</span>
                  <div className="min-w-0">
                    <a
                      href={post.url}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="hover:underline break-words"
                    >
                      {post.title}
                      <ExternalLink className="inline size-3 ml-1 opacity-50" />
                    </a>
                    <p className="text-muted-foreground truncate">{post.url}</p>
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      )}
    </div>
  );
}
