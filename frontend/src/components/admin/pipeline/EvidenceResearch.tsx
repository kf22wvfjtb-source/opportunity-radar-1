import { Card, CardContent } from "@/components/ui/card";
import { JsonViewer } from "./JsonViewer";

interface EvidenceResearchProps {
  evidence: any | null;
  research: any | null;
}

export function EvidenceResearch({ evidence, research }: EvidenceResearchProps) {
  const hasEvidence = evidence !== null && evidence !== undefined;
  const hasResearch = research !== null && research !== undefined;

  if (!hasEvidence && !hasResearch) {
    return (
      <div className="text-sm text-muted-foreground italic p-4">
        Evidence and research stages have not been executed for this run.
      </div>
    );
  }

  return (
    <div className="space-y-6">
      {/* Evidence Section */}
      <Card>
        <CardContent className="p-4 space-y-2">
          <h3 className="text-sm font-semibold">Evidence Extraction</h3>
          {hasEvidence ? (
            <JsonViewer data={evidence} label="evidence" />
          ) : (
            <p className="text-sm text-muted-foreground italic">Not executed</p>
          )}
        </CardContent>
      </Card>

      {/* Research Section */}
      <Card>
        <CardContent className="p-4 space-y-2">
          <h3 className="text-sm font-semibold">Market Research</h3>
          {hasResearch ? (
            <JsonViewer data={research} label="research" />
          ) : (
            <p className="text-sm text-muted-foreground italic">Not executed</p>
          )}
        </CardContent>
      </Card>
    </div>
  );
}
