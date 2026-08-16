import type { SearchResponse } from "@uveriq/contracts";

export interface EvaluationCase {
  readonly id: string;
  readonly query: string;
  readonly route: "fast" | "auto" | "deep";
  readonly expected_titles: readonly string[];
  readonly required_quote_terms: readonly string[];
  readonly minimum_document_recall: number;
  readonly minimum_citation_coverage: number;
  readonly minimum_citation_correctness: number;
  readonly maximum_latency_ms: number;
  readonly maximum_tool_calls: number;
  readonly expected_no_results?: boolean;
  readonly forbidden_titles?: readonly string[];
}

export interface EvaluationDataset {
  readonly version: 1;
  readonly name: string;
  readonly cases: readonly EvaluationCase[];
}

export interface EvaluationObservation {
  readonly case_id: string;
  readonly response: SearchResponse;
}

export interface EvaluationCaseReport {
  readonly case_id: string;
  readonly passed: boolean;
  readonly document_recall: number;
  readonly citation_coverage: number;
  readonly citation_correctness: number;
  readonly required_terms_found: boolean;
  readonly latency_ms: number;
  readonly tool_calls: number;
  readonly tool_budget_compliant: boolean;
}

export interface EvaluationReport {
  readonly dataset: string;
  readonly dataset_version: number;
  readonly passed: boolean;
  readonly case_count: number;
  readonly aggregate: {
    readonly document_recall: number;
    readonly citation_coverage: number;
    readonly citation_correctness: number;
    readonly latency_p50_ms: number;
    readonly latency_p95_ms: number;
    readonly tool_budget_compliance: number;
  };
  readonly cases: readonly EvaluationCaseReport[];
}

function ratio(numerator: number, denominator: number): number {
  return denominator === 0 ? 1 : numerator / denominator;
}

function percentile(values: readonly number[], percentileValue: number): number {
  if (!values.length) return 0;
  const sorted = [...values].sort((left, right) => left - right);
  const index = Math.max(0, Math.ceil(percentileValue * sorted.length) - 1);
  return sorted[index]!;
}

function mean(values: readonly number[]): number {
  return ratio(values.reduce((total, value) => total + value, 0), values.length);
}

export function evaluateDataset(
  dataset: EvaluationDataset,
  observations: readonly EvaluationObservation[],
): EvaluationReport {
  if (dataset.version !== 1 || !dataset.name.trim() || !dataset.cases.length) {
    throw new Error("Evaluation dataset is invalid.");
  }
  const byCase = new Map(observations.map((item) => [item.case_id, item.response]));
  const reports = dataset.cases.map((testCase): EvaluationCaseReport => {
    const response = byCase.get(testCase.id);
    if (!response) throw new Error(`Evaluation observation is missing for ${testCase.id}.`);
    if (response.query !== testCase.query) {
      throw new Error(`Evaluation query does not match for ${testCase.id}.`);
    }
    const expectedTitles = new Set(testCase.expected_titles);
    const expectedResults = response.results.filter((result) => expectedTitles.has(result.title));
    const citationById = new Map(response.citations.map((item) => [item.id, item]));
    const sourceIds = new Set(response.source_files.map((item) => item.id));
    const validCitations = response.citations.filter(
      (citation) =>
        citation.evidence_ids.length > 0 &&
        citation.quote.trim().length > 0 &&
        sourceIds.has(citation.source_file_id),
    );
    const coveredExpected = expectedResults.filter((result) =>
      result.citation_ids.some((id) => citationById.has(id)),
    );
    const quoteCorpus = validCitations.map((item) => item.quote.toLocaleLowerCase()).join("\n");
    const requiredTermsFound = testCase.required_quote_terms.every((term) =>
      quoteCorpus.includes(term.toLocaleLowerCase()),
    );
    const forbiddenPresent = (testCase.forbidden_titles ?? []).some((forbidden) =>
      response.results.some((result) => result.title === forbidden),
    );
    const noResultsExpected = testCase.expected_no_results === true;
    const noResultsObserved = response.results.length === 0;
    const noAnswerCompliant = noResultsExpected ? noResultsObserved : true;
    const documentRecall = noResultsExpected
      ? ratio(Number(noResultsObserved), 1)
      : ratio(expectedResults.length, expectedTitles.size);
    const citationCoverage = noResultsExpected
      ? ratio(Number(response.citations.length === 0), 1)
      : ratio(coveredExpected.length, expectedTitles.size);
    const citationCorrectness = ratio(validCitations.length, response.citations.length);
    const toolCalls = response.meta.trace.length;
    const toolBudgetCompliant = toolCalls <= testCase.maximum_tool_calls;
    const passed =
      noAnswerCompliant &&
      !forbiddenPresent &&
      documentRecall >= testCase.minimum_document_recall &&
      citationCoverage >= testCase.minimum_citation_coverage &&
      citationCorrectness >= testCase.minimum_citation_correctness &&
      requiredTermsFound &&
      response.meta.duration_ms <= testCase.maximum_latency_ms &&
      toolBudgetCompliant;
    return {
      case_id: testCase.id,
      passed,
      document_recall: documentRecall,
      citation_coverage: citationCoverage,
      citation_correctness: citationCorrectness,
      required_terms_found: requiredTermsFound,
      latency_ms: response.meta.duration_ms,
      tool_calls: toolCalls,
      tool_budget_compliant: toolBudgetCompliant,
    };
  });
  return {
    dataset: dataset.name,
    dataset_version: dataset.version,
    passed: reports.every((item) => item.passed),
    case_count: reports.length,
    aggregate: {
      document_recall: mean(reports.map((item) => item.document_recall)),
      citation_coverage: mean(reports.map((item) => item.citation_coverage)),
      citation_correctness: mean(reports.map((item) => item.citation_correctness)),
      latency_p50_ms: percentile(reports.map((item) => item.latency_ms), 0.5),
      latency_p95_ms: percentile(reports.map((item) => item.latency_ms), 0.95),
      tool_budget_compliance: mean(reports.map((item) => Number(item.tool_budget_compliant))),
    },
    cases: reports,
  };
}
