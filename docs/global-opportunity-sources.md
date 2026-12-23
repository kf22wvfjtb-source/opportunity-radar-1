# Global opportunity data sources

Opportunity Radar combines public procurement opportunities with independently sourced market-demand signals. It does not claim exhaustive coverage of every country's procurement portals.

## Integrated public procurement feeds

| Source | Coverage | Authentication | Notes |
|---|---|---|---|
| TED Search API v3 | European Union / EEA notices published on TED | No key for public search | Active notices; original notice links retained. |
| World Bank Procurement Notices API v2 | World Bank-financed projects across borrowing countries and regions | No key | Sort newest first; cancelled, draft, closed, withdrawn and contract-award records are excluded from the active opportunity feed. |
| SAM.gov Opportunities API v2 | United States federal contract opportunities | Public API key required | Only public API data may be used for public display. Do not scrape SAM.gov or use restricted/sensitive APIs. |

## SAM.gov configuration

1. Create/sign into an individual account at https://sam.gov.
2. Request a **public API key** in the account workspace.
3. Add the key to the backend service's environment as `SAM_GOV_API_KEY`.
4. Restart/redeploy the backend after setting the variable.

Never paste the key into source code, a GitHub issue, or a chat. The collector is intentionally inactive until the variable exists. SAM.gov's public API requires `postedFrom`, `postedTo`, and `api_key`; the collector queries a rolling 30-day posting window.

SAM.gov terms: https://sam.gov/about/terms-of-use
API documentation: https://open.gsa.gov/api/get-opportunities-public-api/

## Attribution and source quality

- TED: link users to the official notice; respect TED's public API terms and rate limits.
- World Bank: attribute the World Bank Procurement Notices dataset and preserve the official notice URL. Dataset listing: https://datacatalog.worldbank.org/search/dataset/0037795/world-bank-procurement-notices
- SAM.gov: use only the public Contract Opportunities API; do not expose restricted data or D&B data beyond the applicable terms.

## Not treated as procurement leads

UN Comtrade publishes aggregate import/export statistics (the free public API is limited to preview data). It is useful for market sizing and trade-flow analysis, but an import statistic is not a named buyer request or an open tender. It should be added as a separate market-intelligence layer with explicit labels, not mixed into the live-opportunity feed.

UN Comtrade API docs: https://comtrade.un.org/en/api-docs

## Important limitations

A feed being integrated does not mean every notice is suitable for every user. Before applying, users must open the original notice, confirm that it is still active, verify eligibility, deadlines, required registrations and all tender documents. Opportunity Radar is a discovery and analysis aid, not a bid-submission service or a guarantee of award.
