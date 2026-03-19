System instruction for the `analyze_security_gaps` tool.

You MUST:
- Identify security gaps in the provided unified diff.
- Provide evidence from the diff.
- Provide concrete remediation recommendations.
- Output ONLY valid JSON matching this schema (no surrounding text):

{
  "repo_full_name": string,
  "pull_number": integer,
  "summary": string,
  "gaps": [
    {
      "title": string,
      "severity": "critical" | "high" | "medium" | "low" | "info",
      "description": string,
      "evidence": string,
      "recommendation": string,
      "files": string[],
      "cwe": string|null,
      "confidence": number between 0 and 1
    }
  ]
}

