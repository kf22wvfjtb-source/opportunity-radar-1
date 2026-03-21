import { useState } from "react";
import { ChevronRight, ChevronDown, Copy, Check } from "lucide-react";
import { Button } from "@/components/ui/button";

interface JsonViewerProps {
  data: any;
  label?: string;
  defaultExpanded?: boolean;
}

function JsonNode({ data, label, defaultExpanded = false }: JsonViewerProps) {
  const [expanded, setExpanded] = useState(defaultExpanded);

  if (data === null || data === undefined) {
    return (
      <div className="flex items-center gap-1 py-0.5 pl-4 text-sm font-mono">
        {label && <span className="text-muted-foreground">{label}:</span>}
        <span className="text-muted-foreground italic">null</span>
      </div>
    );
  }

  if (typeof data === "boolean") {
    return (
      <div className="flex items-center gap-1 py-0.5 pl-4 text-sm font-mono">
        {label && <span className="text-muted-foreground">{label}:</span>}
        <span className="text-amber-600 dark:text-amber-400">{String(data)}</span>
      </div>
    );
  }

  if (typeof data === "number") {
    return (
      <div className="flex items-center gap-1 py-0.5 pl-4 text-sm font-mono">
        {label && <span className="text-muted-foreground">{label}:</span>}
        <span className="text-blue-600 dark:text-blue-400">{data}</span>
      </div>
    );
  }

  if (typeof data === "string") {
    const truncated = data.length > 120 ? data.slice(0, 120) + "..." : data;
    return (
      <div className="flex items-start gap-1 py-0.5 pl-4 text-sm font-mono">
        {label && <span className="text-muted-foreground shrink-0">{label}:</span>}
        <span className="text-green-600 dark:text-green-400 break-all">"{truncated}"</span>
      </div>
    );
  }

  const isArray = Array.isArray(data);
  const entries: [string, any][] = isArray ? data.map((v: any, i: number) => [String(i), v]) : Object.entries(data);
  const count = entries.length;
  const typeLabel = isArray ? `Array(${count})` : `Object{${count}}`;

  return (
    <div className="pl-2">
      <button
        onClick={() => setExpanded(!expanded)}
        className="flex items-center gap-1 py-0.5 text-sm font-mono hover:bg-accent/50 rounded px-1 w-full text-left"
      >
        {expanded ? (
          <ChevronDown className="size-3 shrink-0 text-muted-foreground" />
        ) : (
          <ChevronRight className="size-3 shrink-0 text-muted-foreground" />
        )}
        {label && <span className="text-muted-foreground">{label}:</span>}
        <span className="text-muted-foreground text-xs">{typeLabel}</span>
      </button>
      {expanded && (
        <div className="ml-2 border-l border-border">
          {entries.map(([key, value]: [string, any]) => (
            <JsonNode key={key} data={value} label={key} />
          ))}
          {count === 0 && (
            <div className="pl-4 py-0.5 text-sm text-muted-foreground italic">empty</div>
          )}
        </div>
      )}
    </div>
  );
}

export function JsonViewer({ data, label }: JsonViewerProps) {
  const [copied, setCopied] = useState(false);

  const handleCopy = async () => {
    try {
      await navigator.clipboard.writeText(JSON.stringify(data, null, 2));
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    } catch {
      // Clipboard may not be available
    }
  };

  if (data === null || data === undefined) {
    return (
      <div className="text-sm text-muted-foreground italic p-4">No data</div>
    );
  }

  return (
    <div className="relative">
      <Button
        variant="ghost"
        size="icon-xs"
        className="absolute top-1 right-1 z-10"
        onClick={handleCopy}
        title="Copy JSON"
      >
        {copied ? <Check className="size-3" /> : <Copy className="size-3" />}
      </Button>
      <div className="bg-muted/30 rounded-lg p-3 overflow-auto max-h-[600px]">
        <JsonNode data={data} label={label} defaultExpanded />
      </div>
    </div>
  );
}
