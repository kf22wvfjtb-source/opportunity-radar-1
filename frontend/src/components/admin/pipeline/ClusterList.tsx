import { useState } from "react";
import { ChevronDown, ChevronRight, ExternalLink } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import {
  Collapsible,
  CollapsibleContent,
  CollapsibleTrigger,
} from "@/components/ui/collapsible";

interface ClusterListProps {
  clusters: any[] | null;
}

function ClusterCard({ cluster, index }: { cluster: any; index: number }) {
  const [open, setOpen] = useState(false);

  const title = cluster.title || cluster.name || `Cluster ${index + 1}`;
  const postCount = cluster.posts?.length ?? cluster.post_count ?? 0;
  const signalScore = cluster.signal_score;
  const painType = cluster.pain_type;

  return (
    <Collapsible open={open} onOpenChange={setOpen}>
      <CollapsibleTrigger className="w-full">
        <div className="flex items-center gap-3 p-3 rounded-lg border hover:bg-accent/50 transition-colors text-left w-full">
          {open ? (
            <ChevronDown className="size-4 shrink-0 text-muted-foreground" />
          ) : (
            <ChevronRight className="size-4 shrink-0 text-muted-foreground" />
          )}

          <div className="flex-1 min-w-0">
            <div className="flex items-center gap-2 flex-wrap">
              <span className="text-sm font-medium truncate">{title}</span>
              {painType && (
                <Badge variant="outline" className="text-xs">
                  {painType}
                </Badge>
              )}
            </div>
          </div>

          <div className="flex items-center gap-3 shrink-0">
            <span className="text-xs text-muted-foreground">
              {postCount} post{postCount !== 1 ? "s" : ""}
            </span>
            {signalScore !== undefined && signalScore !== null && (
              <Badge variant="secondary" className="text-xs font-mono">
                {typeof signalScore === "number" ? signalScore.toFixed(1) : signalScore}
              </Badge>
            )}
          </div>
        </div>
      </CollapsibleTrigger>

      <CollapsibleContent>
        <div className="ml-7 mt-1 mb-3 border-l-2 border-border pl-4 space-y-1.5">
          {cluster.posts && cluster.posts.length > 0 ? (
            cluster.posts.map((post: any, pIdx: number) => (
              <div
                key={pIdx}
                className="flex items-center gap-2 text-sm py-1"
              >
                <span className="text-muted-foreground text-xs shrink-0">
                  {post.source || post.platform || "-"}
                </span>
                <span className="truncate flex-1" title={post.title}>
                  {post.title}
                </span>
                {post.url && (
                  <a
                    href={post.url}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="shrink-0 text-muted-foreground hover:text-foreground"
                  >
                    <ExternalLink className="size-3" />
                  </a>
                )}
              </div>
            ))
          ) : (
            <p className="text-xs text-muted-foreground italic">No post details available.</p>
          )}
        </div>
      </CollapsibleContent>
    </Collapsible>
  );
}

export function ClusterList({ clusters }: ClusterListProps) {
  if (!clusters || clusters.length === 0) {
    return (
      <div className="text-sm text-muted-foreground italic">
        No cluster data available.
      </div>
    );
  }

  return (
    <div className="space-y-2">
      <h3 className="text-sm font-semibold mb-3">
        Clusters
        <span className="text-muted-foreground font-normal ml-2">({clusters.length})</span>
      </h3>
      <div className="space-y-1.5">
        {clusters.map((cluster, idx) => (
          <ClusterCard key={idx} cluster={cluster} index={idx} />
        ))}
      </div>
    </div>
  );
}
