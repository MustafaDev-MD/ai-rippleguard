import { env, pipeline } from "@huggingface/transformers";
import "./style.css";

env.allowLocalModels = false;
env.useBrowserCache = true;

const MODEL_ID = "Xenova/all-MiniLM-L6-v2";
const EDGE_THRESHOLD = 0.62;
const TRIGGER_THRESHOLD = 0.5;
const MAX_HOPS = 2;
const MAX_CUSTOM_CLAUSES = 20;
const MAX_CUSTOM_CHARACTERS = 25000;

const SAMPLE_CLAUSES = [
  {
    clauseRef: "SEC-04",
    section: "Security Incident Reporting",
    page: 4,
    department: "Security",
    document: "Sample Vendor Policy",
    text: "Vendors must notify the security team within 72 hours of a suspected data breach and preserve incident logs for 1 year.",
  },
  {
    clauseRef: "PROC-12",
    section: "Vendor Procurement",
    page: 8,
    department: "Procurement",
    document: "Sample Vendor Policy",
    text: "Procurement requires finance approval for vendor expenses over $10,000 and legal review of vendor terms before contract signature.",
  },
  {
    clauseRef: "SLA-02",
    section: "Service Availability",
    page: 2,
    department: "Customer Support",
    document: "Sample Service Agreement",
    text: "Customer support must acknowledge priority-one service outages within 2 business hours. Service uptime below 99.9% may qualify customers for service credits.",
  },
  {
    clauseRef: "FIN-07",
    section: "Refund Controls",
    page: 7,
    department: "Finance",
    document: "Sample Service Agreement",
    text: "Finance must review refunds above $5,000. Approved customer refunds must be issued within 10 business days and recorded in the billing ledger.",
  },
  {
    clauseRef: "HR-03",
    section: "Record Retention",
    page: 3,
    department: "Human Resources",
    document: "Sample People Policy",
    text: "Human resources must retain employee records for 7 years and restrict access to authorized HR and legal staff.",
  },
  {
    clauseRef: "COMP-09",
    section: "Training and Audit",
    page: 9,
    department: "Compliance",
    document: "Sample People Policy",
    text: "All employees shall complete annual security training. Compliance must preserve completion evidence for internal audit.",
  },
];

const DEPARTMENT_KEYWORDS = [
  "finance",
  "accounting",
  "billing",
  "procurement",
  "legal",
  "compliance",
  "hr",
  "human resources",
  "operations",
  "it",
  "security",
  "customer support",
  "sales",
  "logistics",
  "audit",
  "management",
  "vendor",
];
const OBLIGATION_KEYWORDS = [
  "must",
  "shall",
  "required",
  "mandatory",
  "prohibited",
  "approval",
  "sla",
  "penalty",
  "audit",
];

const changeInput = document.querySelector("#change-input");
const clausesInput = document.querySelector("#clauses-input");
const analyzeButton = document.querySelector("#analyze-button");
const status = document.querySelector("#status");
const results = document.querySelector("#results");

let extractorPromise;
const embeddingCache = new Map();

function extractEntities(text) {
  const lower = text.toLowerCase();
  const departments = DEPARTMENT_KEYWORDS.filter((department) =>
    new RegExp(`\\b${escapeRegExp(department)}\\b`, "i").test(lower),
  ).map((department) => department.replace(/\b\w/g, (letter) => letter.toUpperCase()));
  const timelines = new Set(
    [...lower.matchAll(/\b\d+\s*(?:business\s+days?|calendar\s+days?|days?|hours?|weeks?|months?|years?)\b/g)]
      .map((match) => match[0]),
  );
  const amounts = new Set(
    [...text.matchAll(/(?:\$|USD|PKR|EUR|GBP)\s?\d+(?:,\d{3})*(?:\.\d+)?|\b\d+(?:\.\d+)?%/gi)]
      .map((match) => match[0].toLowerCase()),
  );
  const obligations = new Set(
    OBLIGATION_KEYWORDS.filter((word) => new RegExp(`\\b${word}\\b`, "i").test(lower)),
  );
  const tokens = new Set([
    ...departments.map((department) => department.toLowerCase()),
    ...timelines,
    ...amounts,
    ...obligations,
  ]);
  return { departments, timelines, amounts, obligations, tokens };
}

function escapeRegExp(value) {
  return value.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
}

function buildClauses(customText) {
  const clauses = SAMPLE_CLAUSES.map((clause, index) => ({
    ...clause,
    id: index + 1,
  }));
  const trimmed = customText.trim();
  if (!trimmed) return clauses;
  if (trimmed.length > MAX_CUSTOM_CHARACTERS) {
    throw new Error("Please keep pasted policy text under 25,000 characters.");
  }

  const customClauses = trimmed
    .split(/\n\s*\n/)
    .map((text) => text.trim())
    .filter((text) => text.length >= 35);
  if (customClauses.length > MAX_CUSTOM_CLAUSES) {
    throw new Error(`Please add no more than ${MAX_CUSTOM_CLAUSES} clauses.`);
  }
  if (customClauses.length === 0) {
    throw new Error("Add at least one clause with 35 or more characters.");
  }

  for (const [index, text] of customClauses.entries()) {
    const entities = extractEntities(text);
    clauses.push({
      id: clauses.length + 1,
      clauseRef: `CUSTOM-${String(index + 1).padStart(2, "0")}`,
      section: "Pasted policy text",
      page: index + 1,
      department: entities.departments[0] || "Custom policy",
      document: "Your pasted policies",
      text,
    });
  }
  return clauses;
}

function getExtractor() {
  if (!extractorPromise) {
    extractorPromise = pipeline("feature-extraction", MODEL_ID, { dtype: "q8" });
  }
  return extractorPromise;
}

async function embedTexts(texts) {
  const missing = [...new Set(texts.filter((text) => !embeddingCache.has(text)))];
  if (missing.length > 0) {
    const extractor = await getExtractor();
    const output = await extractor(missing, { pooling: "mean", normalize: true });
    const vectors = output.tolist();
    missing.forEach((text, index) => embeddingCache.set(text, vectors[index]));
  }
  return texts.map((text) => embeddingCache.get(text));
}

function cosineSimilarity(vectorA, vectorB) {
  let score = 0;
  for (let index = 0; index < vectorA.length; index += 1) {
    score += vectorA[index] * vectorB[index];
  }
  return score;
}

function entityOverlap(entitiesA, entitiesB) {
  const intersection = [...entitiesA].filter((token) => entitiesB.has(token));
  const unionSize = new Set([...entitiesA, ...entitiesB]).size;
  return {
    score: unionSize ? intersection.length / unionSize : 0,
    shared: intersection,
  };
}

function buildGraph(clauses, vectors) {
  const adjacency = clauses.map(() => []);
  const entitySets = clauses.map((clause) => extractEntities(clause.text).tokens);

  for (let left = 0; left < clauses.length; left += 1) {
    for (let right = left + 1; right < clauses.length; right += 1) {
      if (
        clauses[left].document === clauses[right].document &&
        clauses[left].section === clauses[right].section
      ) {
        continue;
      }

      const overlap = entityOverlap(entitySets[left], entitySets[right]);
      const semantic = cosineSimilarity(vectors[left], vectors[right]);
      const weight = 0.8 * semantic + 0.2 * overlap.score;
      if (weight >= EDGE_THRESHOLD) {
        const edge = { weight, shared: overlap.shared };
        adjacency[left].push({ node: right, ...edge });
        adjacency[right].push({ node: left, ...edge });
      }
    }
  }

  const centrality = adjacency.map((neighbors) =>
    clauses.length > 1 ? neighbors.length / (clauses.length - 1) : 0,
  );
  return { adjacency, centrality };
}

function shortestPaths(adjacency, source) {
  const distances = new Map([[source, 0]]);
  const parent = new Map();
  const queue = [source];

  for (let cursor = 0; cursor < queue.length; cursor += 1) {
    const current = queue[cursor];
    if (distances.get(current) >= MAX_HOPS) continue;
    for (const edge of adjacency[current]) {
      if (distances.has(edge.node)) continue;
      distances.set(edge.node, distances.get(current) + 1);
      parent.set(edge.node, { node: current, edge });
      queue.push(edge.node);
    }
  }
  return { distances, parent };
}

function pathEdges(parent, source, target) {
  const edges = [];
  let current = target;
  while (current !== source) {
    const step = parent.get(current);
    if (!step) return [];
    edges.unshift(step.edge);
    current = step.node;
  }
  return edges;
}

function classifySeverity(score) {
  if (score >= 0.72) return "High";
  if (score >= 0.48) return "Medium";
  return "Low";
}

function ruleDeltas(change, clause) {
  const oldEntities = extractEntities(clause);
  const newEntities = extractEntities(change);
  const deltas = [];
  const oldTimeline = [...oldEntities.timelines].sort().join(", ") || "Unspecified";
  const newTimeline = [...newEntities.timelines].sort().join(", ") || "Unspecified";
  const oldAmounts = [...oldEntities.amounts].sort().join(", ") || "Unspecified";
  const newAmounts = [...newEntities.amounts].sort().join(", ") || "Unspecified";

  if (oldTimeline !== newTimeline && (oldEntities.timelines.size || newEntities.timelines.size)) {
    deltas.push(`Timeline shift: existing ${oldTimeline}; proposed ${newTimeline}`);
  }
  if (oldAmounts !== newAmounts && (oldEntities.amounts.size || newEntities.amounts.size)) {
    deltas.push(`Threshold shift: existing ${oldAmounts}; proposed ${newAmounts}`);
  }
  if (!deltas.length) deltas.push("Policy logic or obligation shift");
  return deltas;
}

function assessImpacts(change, clauses, queryVector, clauseVectors, graph) {
  const triggers = clauses
    .map((clause, index) => ({
      clause,
      index,
      relevance: cosineSimilarity(queryVector, clauseVectors[index]),
    }))
    .sort((left, right) => right.relevance - left.relevance);
  const matched = triggers.filter((trigger) => trigger.relevance >= TRIGGER_THRESHOLD);

  if (!matched.length) {
    return {
      matched: false,
      closest: triggers.slice(0, 3),
      findings: [],
    };
  }

  const bestFindings = new Map();
  for (const trigger of matched.slice(0, 5)) {
    const source = trigger.index;
    const directScore = Math.min(
      1,
      0.7 * trigger.relevance + 0.2 + 0.1 * graph.centrality[source],
    );
    const directSeverity = classifySeverity(directScore);
    bestFindings.set(source, {
      clause: trigger.clause,
      score: directScore,
      severity: directSeverity,
      hops: 0,
      trigger: trigger.clause,
      shared: [],
      deltas: ruleDeltas(change, trigger.clause.text),
    });

    const { distances, parent } = shortestPaths(graph.adjacency, source);
    for (const [target, hops] of distances) {
      if (hops === 0) continue;
      const path = pathEdges(parent, source, target);
      if (!path.length) continue;
      const averageWeight = path.reduce((total, edge) => total + edge.weight, 0) / path.length;
      const score = Math.min(
        1,
        (0.55 * trigger.relevance +
          0.3 * averageWeight +
          0.15 * graph.centrality[target]) *
          0.75 ** (hops - 1),
      );
      if (score < 0.3) continue;

      const current = bestFindings.get(target);
      if (!current || score > current.score) {
        const clause = clauses[target];
        bestFindings.set(target, {
          clause,
          score,
          severity: classifySeverity(score),
          hops,
          trigger: trigger.clause,
          shared: path[path.length - 1].shared,
          deltas: ruleDeltas(change, clause.text),
        });
      }
    }
  }

  const findings = [...bestFindings.values()].sort((left, right) => right.score - left.score);
  return { matched: true, findings };
}

function recommendation(finding) {
  const department = finding.clause.department;
  if (finding.severity === "High") {
    return `Review ${finding.clause.clauseRef} with ${department} before rollout and align any related workflows.`;
  }
  if (finding.severity === "Medium") {
    return `Notify ${department} and reconcile the change with ${finding.clause.section}.`;
  }
  return `Share the change with ${department} owners during the next policy review.`;
}

function appendText(parent, tagName, className, text) {
  const element = document.createElement(tagName);
  if (className) element.className = className;
  element.textContent = text;
  parent.append(element);
  return element;
}

function renderNoMatches(result) {
  const card = document.createElement("article");
  card.className = "panel result-panel";
  appendText(card, "h2", "", "No clauses crossed the match threshold");
  appendText(
    card,
    "p",
    "muted",
    "Here are the closest clauses in the sample and any pasted policies.",
  );
  const list = document.createElement("ol");
  list.className = "closest-list";
  for (const item of result.closest) {
    const entry = document.createElement("li");
    appendText(entry, "strong", "", `${item.clause.clauseRef} · ${item.clause.department}`);
    appendText(
      entry,
      "span",
      "muted",
      `Similarity ${(item.relevance * 100).toFixed(1)}% · ${item.clause.text}`,
    );
    list.append(entry);
  }
  card.append(list);
  results.replaceChildren(card);
}

function renderFindings(findings) {
  const counts = { High: 0, Medium: 0, Low: 0 };
  const roles = new Set();
  const section = document.createElement("section");
  section.className = "panel result-panel";
  const heading = document.createElement("div");
  heading.className = "section-heading";
  const titleGroup = document.createElement("div");
  appendText(titleGroup, "p", "eyebrow", "ANALYSIS COMPLETE");
  appendText(titleGroup, "h2", "", `${findings.length} potentially affected clause${findings.length === 1 ? "" : "s"}`);
  heading.append(titleGroup);

  const severityTotal = document.createElement("div");
  severityTotal.className = "severity-total";
  for (const level of ["High", "Medium", "Low"]) {
    counts[level] = findings.filter((finding) => finding.severity === level).length;
    const pill = document.createElement("span");
    pill.className = `severity-pill ${level.toLowerCase()}`;
    pill.textContent = `${level} ${counts[level]}`;
    severityTotal.append(pill);
  }
  heading.append(severityTotal);
  section.append(heading);

  for (const finding of findings) {
    const card = document.createElement("article");
    card.className = "finding";
    const cardHeading = document.createElement("div");
    cardHeading.className = "finding-heading";
    appendText(
      cardHeading,
      "span",
      `severity-pill ${finding.severity.toLowerCase()}`,
      finding.severity,
    );
    appendText(
      cardHeading,
      "h3",
      "",
      `${finding.clause.clauseRef} · ${finding.clause.department}`,
    );
    appendText(
      cardHeading,
      "span",
      "score",
      `${(finding.score * 100).toFixed(1)}% · ${finding.hops} hop${finding.hops === 1 ? "" : "s"}`,
    );
    card.append(cardHeading);

    appendText(card, "p", "clause-text", finding.clause.text);
    appendText(
      card,
      "p",
      "muted",
      `Source: ${finding.clause.document}, ${finding.clause.section}, page ${finding.clause.page}`,
    );
    appendText(card, "h4", "", "Detected rule changes");
    const deltaList = document.createElement("ul");
    for (const delta of finding.deltas) appendText(deltaList, "li", "", delta);
    card.append(deltaList);

    appendText(card, "h4", "", "Suggested follow-up");
    appendText(card, "p", "", recommendation(finding));
    const role = finding.clause.department;
    roles.add(role);
    section.append(card);
  }

  const roleSummary = document.createElement("p");
  roleSummary.className = "muted role-summary";
  roleSummary.textContent = `Departments to review: ${[...roles].join(", ") || "None detected"}`;
  section.append(roleSummary);
  results.replaceChildren(section);
}

async function runAnalysis() {
  const change = changeInput.value.trim();
  if (!change) {
    status.textContent = "Enter a proposed change to start the analysis.";
    changeInput.focus();
    return;
  }

  analyzeButton.disabled = true;
  results.replaceChildren();
  try {
    const clauses = buildClauses(clausesInput.value);
    status.textContent = "Loading the embedding model and analyzing clauses in your browser…";
    const vectors = await embedTexts([change, ...clauses.map((clause) => clause.text)]);
    const graph = buildGraph(clauses, vectors.slice(1));
    const result = assessImpacts(change, clauses, vectors[0], vectors.slice(1), graph);
    if (result.matched) {
      renderFindings(result.findings);
      status.textContent = "Analysis complete. Your text was processed in this browser.";
    } else {
      renderNoMatches(result);
      status.textContent = "Analysis complete. No clauses crossed the match threshold.";
    }
  } catch (error) {
    status.textContent = error instanceof Error ? error.message : "Analysis failed.";
    results.replaceChildren();
    if (extractorPromise && !embeddingCache.size) extractorPromise = undefined;
  } finally {
    analyzeButton.disabled = false;
  }
}

analyzeButton.addEventListener("click", runAnalysis);
for (const button of document.querySelectorAll(".example")) {
  button.addEventListener("click", () => {
    changeInput.value = button.dataset.prompt || "";
    changeInput.focus();
  });
}
