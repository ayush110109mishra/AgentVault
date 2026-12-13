# AgentVault — Day 1 Repository Audit & FastAPI Migration Plan

---

## 1. Route Inventory

All backend HTTP routes are defined in `server.ts` with `express.json({ limit: '15mb' })` middleware.

### `GET /api/health` and `POST /api/health`
- **Handlers**: `server.ts` lines 32–66 (both methods execute identical logic).
- **Request Body**: None (ignored for both `GET` and `POST`).
- **Response Body (`200 OK`)**:
  ```ts
  {
    status: 'ok',                                    // string literal 'ok'
    activeProvider: ModelProviderType,               // 'open-weight' | 'ollama' | 'gemini' | 'offline-engine'
    model: string,
    isOpenWeight: boolean,
    providerStatus: 'connected' | 'offline' | 'unconfigured' | 'error',
    license: string,
    endpoint: string,                                // providerInfo.endpoint || 'local'
    details?: string,
    hasGeminiKey: boolean,
    registeredAgentsCount: number,                   // REGISTERED_AGENTS.length (6)
    timestamp: number                                // Date.now() (epoch ms)
  }
  ```
- **Validation / Error Responses / Security Checks**: None.
- **Calls from `src/domain/`**:
  - `checkActiveProviderHealth()` (`src/domain/model-service.ts`)
  - `getProviderConfiguration()` (`src/domain/model-service.ts`)
  - `REGISTERED_AGENTS` (`src/domain/agent-registry.ts`)

---

### `GET /api/model-status`
- **Handler**: `server.ts` lines 68–71
- **Request Body**: None.
- **Response Body (`200 OK`)**: `ModelProviderInfo`
  ```ts
  {
    provider: 'open-weight' | 'ollama' | 'gemini' | 'offline-engine',
    model: string,
    isOpenWeight: boolean,
    status: 'connected' | 'offline' | 'unconfigured' | 'error',
    endpoint?: string,
    license: string,
    details?: string
  }
  ```
- **Validation / Error Responses / Security Checks**: None.
- **Calls from `src/domain/`**:
  - `checkActiveProviderHealth()` (`src/domain/model-service.ts`)

---

### `POST /api/plan`
- **Handler**: `server.ts` lines 218–342
- **Request Body**:
  ```ts
  {
    goal: string,
    context?: any
  }
  ```
- **Validation & Error Responses**:
  - If `!goal || typeof goal !== 'string' || goal.trim().length === 0`:
    - **Status**: `400 Bad Request`
    - **Body**: `{ error: 'Goal is required.' }`
- **Security / Graph Checks**:
  - Calls `validatePlanGraph(...)` on model-generated steps. If `graphValidation.valid === false`, falls back to `generateFallbackPlan(goal, context)` and returns `isFallback: true`.
  - Evaluates workflow policy via `evaluateWorkflowPolicy(steps, taskType, goal)`.
  - If `executeInference(...)` or JSON parsing throws, catches and falls back to `generateFallbackPlan(goal, context)` with `200 OK` and `isFallback: true`.
- **Response Body (`200 OK`)**:
  - **Model-generated success**:
    ```ts
    {
      plan: {
        id: string,                                  // 'plan-' + 7 random alphanumeric chars
        goal: string,
        taskType: TaskType,
        steps: WorkflowStep[],
        requiresApproval: boolean,                   // parsedJson.requiresApproval || policy.requiresApproval
        approvalReason: string,                      // parsedJson.approvalReason || policy.reasons.join(' ')
        limitations: string[],
        plannerType: 'gemini' | 'open_weight',
        createdAt: number
      },
      policy: PolicyEvaluation,
      isFallback: false,
      modelUsed: string,
      provider: ModelProviderType
    }
    ```
  - **Fallback response** (invalid graph or inference error):
    ```ts
    {
      plan: {
        id: string,
        goal: string,
        taskType: TaskType,
        steps: WorkflowStep[],
        requiresApproval: boolean,
        approvalReason: string,
        limitations: string[],
        plannerType: 'rule_based_fallback',
        createdAt: number
      },
      policy: PolicyEvaluation,
      isFallback: true,
      message: string
    }
    ```
- **Calls from `src/domain/`**:
  - `REGISTERED_AGENTS` (`src/domain/agent-registry.ts`)
  - `executeInference()` (`src/domain/model-service.ts`)
  - `extractJsonFromText()` (`src/domain/model-provider.ts`)
  - `validatePlanGraph()`, `evaluateWorkflowPolicy()` (`src/domain/policies.ts`)

---

### `POST /api/execute-step`
- **Handler**: `server.ts` lines 345–526
- **Request Body**:
  ```ts
  {
    stepId: string,
    agentId: string,
    goal: string,
    stepTitle: string,
    stepDescription: string,
    stepInput?: any,
    upstreamOutputs?: Record<string, any>,
    approvalGranted?: boolean,
    requestedTools?: string[]
  }
  ```
- **Validation, Security Checks & Error Responses** (executed in this exact order):
  1. **Registered Agent Existence** (`getAgentById(agentId)`):
     - If not found: **`400 Bad Request`**
     - Body: ``{ error: `Security Error: Unregistered agent ID: ${agentId}` }``
  2. **Tool Sandboxing (Default-Deny)** (if `requestedTools && Array.isArray(requestedTools) && requestedTools.length > 0`):
     - Case-insensitive match against `agent.availableTools`.
     - If tool not found: **`403 Forbidden`**
       - Body: ``{ error: `Security Violation: Agent "${agent.name}" requested undeclared tool "${toolName}". Default-deny enforced.` }``
     - If `!tool.isAvailable`: **`403 Forbidden`**
       - Body: ``{ error: `Security Violation: Tool "${tool.name}" is disabled in the active sandbox profile.` }``
  3. **Server-Side Approval Gate** (`evaluateWorkflowPolicy([{ agentId, title: stepTitle, requestedTools }], 'general', goal || '')`):
     - If `stepPolicy.requiresApproval && approvalGranted !== true`: **`403 Forbidden`**
     - Body:
       ```ts
       {
         error: `Approval Gate Violation: Step "${stepTitle}" (${agent.name}) requires explicit human authorization prior to execution.`,
         requiresApproval: true,
         policy: PolicyEvaluation
       }
       ```
  4. **Unhandled Execution Error** (outer `try/catch`):
     - **`500 Internal Server Error`**
     - Body:
       ```ts
       {
         success: false,
         error: string,                              // error?.message || 'Agent execution failed'
         stepId: string,
         agentId: string
       }
       ```
- **Response Body (`200 OK`)**:
  ```ts
  {
    success: true,
    output: any,                                     // JSON from model inference or local domain executor
    durationMs: number,
    agentId: string,
    stepId: string,
    isFallback: boolean                              // !usedModelInference
  }
  ```
- **Calls from `src/domain/`**:
  - `getAgentById()` (`src/domain/agent-registry.ts`)
  - `evaluateWorkflowPolicy()` (`src/domain/policies.ts`)
  - `executeInference()` (`src/domain/model-service.ts`)
  - `extractJsonFromText()` (`src/domain/model-provider.ts`)
  - `analyzeCodeForReview()`, `auditCodeSecurity()`, `computeRealStatistics()` (`src/domain/agent-executors.ts`)

---

### `POST /api/verify-step`
- **Handler**: `server.ts` lines 529–582
- **Request Body**:
  ```ts
  {
    stepId: string,
    agentId: string,
    agentOutput: any,
    upstreamOutputs?: Record<string, any>
  }
  ```
- **Validation / Error Responses / Security Checks**:
  - No HTTP error status codes; performs deterministic checks:
    1. **Output Schema Integrity**: checks `agentOutput` is a non-empty object or non-empty trimmed string.
    2. **Upstream Context Consumption**: if `upstreamOutputs` has keys, records a passing check.
    3. **Hallucination / Live Web Claims**: checks lowercased JSON string of `agentOutput` for `http://`, `https://`, or `www.` and pushes a warning.
    4. **Ungrounded Financial Claims**: checks lowercased JSON string of `agentOutput` for `'guaranteed roi'` or `'zero risk'` and pushes to `unverifiedClaims`.
  - Status logic: `!passedAll ? 'failed' : (warnings.length > 0 || unverifiedClaims.length > 0) ? 'warning' : 'passed'`.
- **Response Body (`200 OK`)**:
  ```ts
  {
    validation: ValidationResult
  }
  ```
- **Calls from `src/domain/`**: None (uses `ValidationResult` type from `src/domain/types.ts`).

---

### `POST /api/synthesize`
- **Handler**: `server.ts` lines 585–661
- **Request Body**:
  ```ts
  {
    goal: string,
    steps: WorkflowStep[]                            // optional/nullable; defaults to (steps || [])
  }
  ```
- **Validation / Error Responses / Security Checks**:
  - None. If `executeInference(...)` or JSON parsing fails, catches and returns deterministic fallback synthesis with `200 OK`.
- **Response Body (`200 OK`)**:
  - **Model-generated success**:
    ```ts
    {
      summary: string,
      sections: { title: string; content: string }[],
      unresolvedQuestions?: string[],
      caveats: string[],
      validationOverview: {
        totalSteps: number,
        passedChecks: number,
        warningsCount: number
      },
      provider: ModelProviderType,
      model: string
    }
    ```
  - **Deterministic fallback**:
    ```ts
    {
      summary: string,
      sections: { title: string; content: string }[],
      caveats: string[],
      validationOverview: {
        totalSteps: number,
        passedChecks: number,
        warningsCount: number
      }
    }
    ```
- **Calls from `src/domain/`**:
  - `executeInference()` (`src/domain/model-service.ts`)
  - `extractJsonFromText()` (`src/domain/model-provider.ts`)

---

### Non-API Route (Static / SPA Serving)
- `GET *` (production only in `setupViteOrStatic()`): serves `dist/index.html`; in dev mode, mounts Vite middleware.

---

## 2. Data Model Inventory

### From `src/domain/types.ts`

- **`TaskType`**: `'research' | 'data_analysis' | 'code_review' | 'security_audit' | 'writing' | 'general'`
- **`RiskLevel`**: `'low' | 'medium' | 'high'`
- **`StepStatus`**: `'pending' | 'running' | 'waiting_for_approval' | 'completed' | 'failed' | 'skipped' | 'cancelled'`
- **`WorkflowStatus`**: `'draft' | 'awaiting_approval' | 'running' | 'paused' | 'completed' | 'failed' | 'cancelled'`
- **`EventType`**: `'plan_created' | 'approval_requested' | 'approval_granted' | 'approval_rejected' | 'step_started' | 'step_completed' | 'step_failed' | 'step_retried' | 'run_paused' | 'run_resumed' | 'run_cancelled' | 'validation_completed'`

- **`AgentPermissions`**:
  - `readSuppliedInputs: boolean`
  - `analyzeData: boolean`
  - `generateText: boolean`
  - `useConfiguredExternalTools: boolean`
  - `performExternalSideEffects: boolean`
  - `scopeList: string[]`

- **`AgentTool`**:
  - `name: string`
  - `description: string`
  - `isAvailable: boolean`
  - `category: 'read' | 'compute' | 'verify' | 'external' | 'synthesis'`

- **`Agent`**:
  - `id: string`
  - `name: string`
  - `version: string`
  - `role: string`
  - `description: string`
  - `capabilities: string[]`
  - `supportedInputTypes: string[]`
  - `expectedOutput: string`
  - `availableTools: AgentTool[]`
  - `permissions: AgentPermissions`
  - `riskProfile: RiskLevel`
  - `systemInstruction: string`
  - `isLocallyRegistered: boolean`
  - `externalIdentityVerified: boolean`

- **`WorkflowStep`**:
  - `id: string`
  - `agentId: string`
  - `title: string`
  - `description: string`
  - `dependsOn: string[]`
  - `input: Record<string, any>`
  - `expectedOutput: string`
  - `risk: RiskLevel`
  - `status: StepStatus`
  - `startedAt?: number`
  - `completedAt?: number`
  - `durationMs?: number`
  - `output?: any`
  - `error?: string`
  - `validation?: ValidationResult`
  - `retryCount?: number`

- **`WorkflowPlan`**:
  - `id: string`
  - `goal: string`
  - `taskType: TaskType`
  - `steps: WorkflowStep[]`
  - `requiresApproval: boolean`
  - `approvalReason: string`
  - `limitations: string[]`
  - `plannerType: 'open_weight' | 'gemma' | 'gemini' | 'rule_based_fallback'`
  - `createdAt: number`

- **`ValidationCheck`**:
  - `name: string`
  - `passed: boolean`
  - `details: string`

- **`ValidationResult`**:
  - `stepId: string`
  - `status: 'passed' | 'warning' | 'failed'`
  - `checksPerformed: ValidationCheck[]`
  - `warnings: string[]`
  - `unverifiedClaims: string[]`
  - `limitations: string[]`
  - `validatedAt: number`

- **`ApprovalRequest`**:
  - `planId: string`
  - `runId: string`
  - `requestedAt: number`
  - `riskLevel: RiskLevel`
  - `reason: string`
  - `proposedSteps: { id: string; agentName: string; title: string; risk: RiskLevel }[]`
  - `requestedTools: string[]`
  - `expectedSideEffects: string[]`

- **`ExecutionEvent`**:
  - `id: string`
  - `runId: string`
  - `stepId?: string`
  - `agentId?: string`
  - `agentName?: string`
  - `eventType: EventType`
  - `timestamp: number`
  - `status: WorkflowStatus | StepStatus`
  - `durationMs?: number`
  - `message: string`
  - `details?: Record<string, any>`
  - `error?: string`

- **`WorkflowRun`**:
  - `id: string`
  - `planId: string`
  - `goal: string`
  - `taskType: TaskType`
  - `steps: WorkflowStep[]`
  - `status: WorkflowStatus`
  - `requiresApproval: boolean`
  - `approvalReason: string`
  - `limitations: string[]`
  - `createdAt: number`
  - `startedAt?: number`
  - `completedAt?: number`
  - `currentStepIndex: number`
  - `finalSynthesis?: string`
  - `finalReport?: { summary: string; sections: { title: string; content: string }[]; unresolvedQuestions?: string[]; caveats: string[]; validationOverview: { totalSteps: number; passedChecks: number; warningsCount: number } }`

- **`CsvColumnSummary`**:
  - `name: string`
  - `type: 'numeric' | 'string' | 'date'`
  - `nullCount: number`
  - `uniqueCount: number`
  - `min?: number`
  - `max?: number`
  - `mean?: number`
  - `median?: number`
  - `stdDev?: number`
  - `sum?: number`
  - `sampleValues: (string | number)[]`

- **`CsvAnalysisResult`**:
  - `fileName: string`
  - `rowCount: number`
  - `columnCount: number`
  - `columns: CsvColumnSummary[]`
  - `anomalies: { column: string; rowIndices: number[]; reason: string; value: any }[]`
  - `groupAggregations?: Record<string, Record<string, number>>`
  - `generatedSummaryMarkdown: string`
  - `parsedAt: number`

- **`AppSettings`**:
  - `autoSpeakResults: boolean`
  - `speechVoiceName: string`
  - `speechRate: number`
  - `speechPitch: number`
  - `stepTimeoutSeconds: number`
  - `showAdvancedLogs: boolean`
  - `preferredModel: string`

### Additional Domain Types Outside `types.ts`

- **`src/domain/policies.ts`**:
  - `PolicyEvaluation`: `{ allowed: boolean; requiresApproval: boolean; computedRisk: RiskLevel; reasons: string[]; expectedSideEffects: string[]; disallowedReasons: string[] }`
- **`src/domain/model-provider.ts`**:
  - `ModelProviderType`: `'open-weight' | 'ollama' | 'gemini' | 'offline-engine'`
  - `ModelProviderInfo`: `{ provider: ModelProviderType; model: string; isOpenWeight: boolean; status: 'connected' | 'offline' | 'unconfigured' | 'error'; endpoint?: string; license: string; details?: string }`
  - `GenerateOptions`: `{ prompt: string; systemInstruction?: string; jsonMode?: boolean; temperature?: number; maxTokens?: number }`
  - `ModelResponse`: `{ text: string; provider: ModelProviderType; model: string; durationMs: number; rawJson?: any }`
- **`src/domain/model-service.ts`**:
  - `ProviderConfiguration`: `{ provider: ModelProviderType; model: string; ollamaBaseUrl: string; openWeightApiUrl: string; openWeightApiKey?: string; hasGeminiKey: boolean }`
- **`src/domain/agent-executors.ts`**:
  - `CodeReviewFinding`: `{ severity: 'HIGH' | 'MEDIUM' | 'LOW'; line?: number; issue: string; category: string; recommendation: string }`
  - `SecurityVulnerability`: `{ cwe: string; owaspCategory: string; severity: 'CRITICAL' | 'HIGH' | 'MEDIUM' | 'LOW'; description: string; evidence: string; remediation: string }`
  - `DataAnalystOutput`: `{ agent: string; recordCount: number; computedMetrics: Record<string, { mean: number; median: number; min: number; max: number; count: number }>; keyTrends: string[]; anomalies: string[]; limitations: string[] }`

---

## 3. Domain Logic Inventory

### `src/domain/agent-registry.ts`
- `REGISTERED_AGENTS` (exported `const Agent[]`): Static in-memory array of the 6 registered agents (`research-agent`, `data-analyst`, `verification-agent`, `writer-agent`, `code-review-agent`, `security-auditor`).
- `getAgentById(id: string)`: Looks up an agent in `REGISTERED_AGENTS` by exact `id` and returns `Agent | undefined`.
- `getAgentsByCapability(capability: string)`: Case-insensitively filters `REGISTERED_AGENTS` by matching `capability` against `capabilities`, `name`, or `description`, returning `Agent[]`.

### `src/domain/policies.ts`
- `evaluateWorkflowPolicy(steps, taskType, userGoal)`: Deterministically evaluates agent existence, risk profiles, requested tool allowlists/availability, and goal/taskType keywords; returns `PolicyEvaluation`.
- `validatePlanGraph(plan)`: Validates non-empty steps, registered `agentId`s, dependency existence, self-dependency, and DAG acyclicity via Kahn's topological sort; returns `{ valid: boolean; errors: string[] }`.

### `src/domain/model-service.ts`
- `getProviderConfiguration()`: Reads `process.env` (`MODEL_PROVIDER`, `OLLAMA_BASE_URL`, `OLLAMA_MODEL`, `OPEN_WEIGHT_API_URL`, `OPEN_WEIGHT_API_KEY`, `OPEN_WEIGHT_MODEL`, `GEMINI_API_KEY`) and returns `ProviderConfiguration`.
- `checkActiveProviderHealth()`: Pings the active provider (`ollama`, `open-weight`, `gemini`, or `offline-engine`) and returns `Promise<ModelProviderInfo>`.
- `executeInference(options: GenerateOptions)`: Executes LLM inference against Ollama, OpenAI-compatible open-weight endpoints, or Gemini (throwing an `Error` if offline/unreachable) and returns `Promise<ModelResponse>`.

### `src/domain/model-provider.ts`
- `extractJsonFromText<T = any>(text: string)`: Strips optional markdown ```` ```json ```` / ```` ``` ```` code fences from `text` and parses it with `JSON.parse`, returning `T`.

### `src/domain/agent-executors.ts`
- `analyzeCodeForReview(codeSnippet: string)`: Scans code line-by-line for `eval()`/`new Function()`, `==`, `.then()` without `.catch()`, `: any`, and `console.log()`; returns `{ findings: CodeReviewFinding[]; qualityScore: number }`.
- `auditCodeSecurity(content: string)`: Scans content line-by-line for hardcoded secrets (`CWE-798`), SQL injection (`CWE-89`), command injection (`CWE-78`), and cleartext HTTP (`CWE-319`); returns `{ vulnerabilities: SecurityVulnerability[]; threatLevel: 'LOW' | 'MEDIUM' | 'HIGH' | 'CRITICAL'; passedOwaspChecks: string[] }`.
- `computeRealStatistics(numbers: number[])`: Computes descriptive statistics over a numeric array; returns `{ mean: number; median: number; min: number; max: number; stdDev: number; count: number }` (all rounded to 2 decimal places).

---

## 4. State & Persistence Audit

- **Backend Persistence**: **None.** There is no database, no filesystem persistence, and no external state store anywhere in `server.ts` or `src/domain/`. All backend endpoints are stateless per request.
- **Where State Is Held**:
  1. **Static Agent Registry**: `REGISTERED_AGENTS` in `src/domain/agent-registry.ts` is a hardcoded in-memory array of 6 agents. No mutations occur at runtime, and any hypothetical runtime state in the Node process is lost on server restart.
  2. **Environment Configuration**: Loaded into `process.env` via `dotenv.config()` in `server.ts`.
  3. **Client-Side (Browser) Persistence Only**: `src/services/persistence.ts` stores `WorkflowRun[]` (max 30), `ExecutionEvent[]` (max 200), and `AppSettings` in `window.localStorage` (`agentvault_runs_v1`, `agentvault_events_v1`, `agentvault_settings_v1`), with an in-memory `memoryStore: Record<string, string>` fallback if `localStorage` is unavailable.
- **Confirmation**: All backend execution state (plans, step outputs, verification results, synthesis reports) is **not persisted on the server** and is **lost on server restart** (or page/storage clear on the client).

---

## 5. Test Coverage Audit

### File-by-File Coverage in `tests/`
1. `tests/agent-executors.test.ts` (4 tests):
   - Static code review defect detection (`eval`, `==`, unhandled `.then`, `: any`, `console.log`).
   - Clean code producing 0 findings / score 100 / `LOW` threat level.
   - Security auditor flagging hardcoded secrets (`CWE-798`), SQLi (`CWE-89`), command injection (`CWE-78`), and cleartext HTTP.
   - `computeRealStatistics` exact math and empty-array handling.
2. `tests/csv-analyzer.test.ts` (4 tests):
   - RFC-compliant quoted CSV parsing with commas.
   - Product & Sales group aggregation (`sales_by_product`) and markdown summary.
   - Edge cases: empty file throws, header-only throws, missing/`N/A`/`null` values.
   - Descriptive statistics + outlier anomaly detection.
3. `tests/model-provider.test.ts` (3 tests):
   - `extractJsonFromText` with plain JSON, ```` ```json ````, and ```` ``` ```` blocks.
   - `getProviderConfiguration` return shape.
   - `checkActiveProviderHealth` return shape and valid status/provider enums.
4. `tests/policies-and-rbac.test.ts` (5 tests):
   - Approval enforcement on `code_review` and `security_audit`.
   - Default-deny on undeclared tools and `isAvailable: false` tools.
   - Risk elevation to `high` on mutation keywords (`delete`).
   - `REGISTERED_AGENTS` integrity (6 agents, `performExternalSideEffects === false`).
   - `validatePlanGraph` for valid DAG, unregistered agent, and missing dependency.
5. `tests/server-security-and-workflow.test.ts` (10 `test()` blocks defined):
   - `GET /api/health`
   - `GET /api/model-status`
   - `POST /api/plan` 400 validation on empty/missing `goal`
   - `POST /api/plan` DAG generation with `verification-agent`
   - `POST /api/execute-step` 400 on unregistered `agentId`
   - `POST /api/execute-step` 403 when `approvalGranted: false`
   - `POST /api/execute-step` 403 default-deny on undeclared tool
   - `POST /api/execute-step` 200 execution when `approvalGranted: true`
   - `POST /api/verify-step` schema failure, ungrounded financial claim warning, external URL warning, and clean pass
   - `POST /api/synthesize` structured executive brief

### README Claim vs. Actual Test Execution
- **README Claim**: `19/19 Passing`.
- **Actual `npm test` (`tsx --test tests/**/*.test.ts`) Result**:
  - **25 tests executed, 25 passed, 0 failed, 0 skipped, 0 cancelled** (`duration_ms 12833.5168`).
  - Note: The suite has grown beyond the README's 19-test list (25 executed tests reported by `node:test`; `server-security-and-workflow.test.ts` contains 10 `test()` definitions, with 9 printed before `ℹ tests 25`).

---

## 6. FastAPI Migration Plan

### 1:1 Route Mapping

> **Compatibility Note**: To avoid breaking the frontend (`src/services/api.ts`), FastAPI should mount the v1 router at `/api` (or expose `/api/v1` with `/api` aliases).

| Express Route (`server.ts`) | FastAPI Endpoint | Planned Module | Critical Behavioral Parity Requirements |
| :--- | :--- | :--- | :--- |
| `GET /api/health` | `GET /api/health` (or `/api/v1/health`) | `backend/app/api/v1/health.py` | Exact JSON keys: `status` (`"ok"`), `activeProvider`, `model`, `isOpenWeight`, `providerStatus`, `license`, `endpoint` (default `"local"`), `details`, `hasGeminiKey`, `registeredAgentsCount`, `timestamp` (epoch ms). |
| `POST /api/health` | `POST /api/health` (or `/api/v1/health`) | `backend/app/api/v1/health.py` | Frontend `checkServerHealth()` explicitly calls `POST /api/health`. Must accept empty body and return identical `200 OK` JSON as `GET`. |
| `GET /api/model-status` | `GET /api/model-status` (or `/api/v1/model-status`) | `backend/app/api/v1/health.py` | Exact `ModelProviderInfo` keys: `provider`, `model`, `isOpenWeight`, `status`, `endpoint`, `license`, `details`. |
| `POST /api/plan` | `POST /api/plan` (or `/api/v1/plan`) | `backend/app/api/v1/plan.py` | Empty/missing/non-string `goal` must return **`400`** with `{"error": "Goal is required."}`. Invalid DAG or offline/erroring LLM must **not** return 500; must return **`200`** with `generateFallbackPlan` output and `isFallback: true`. Exact `plan` and `policy` field names (`camelCase`). |
| `POST /api/execute-step` | `POST /api/execute-step` (or `/api/v1/execute-step`) | `backend/app/api/v1/execute.py` | **Exact security gate order**: (1) Unregistered `agentId` -> **`400`** `{"error": "Security Error: Unregistered agent ID: ..."}`; (2) Undeclared or `isAvailable=false` tool in `requestedTools` (case-insensitive) -> **`403`** `{"error": "Security Violation: ..."}`; (3) `stepPolicy.requiresApproval && approvalGranted is not True` -> **`403`** `{"error": "Approval Gate Violation: ...", "requiresApproval": true, "policy": ...}`. Unhandled runtime errors -> **`500`** `{"success": false, "error": ..., "stepId": ..., "agentId": ...}`. |
| `POST /api/verify-step` | `POST /api/verify-step` (or `/api/v1/verify-step`) | `backend/app/api/v1/verify.py` | Always returns **`200`** with `{"validation": ValidationResult}`. Exact check names (`Output Schema Integrity`, `Upstream Context Consumption`), URL substring check (`http://`, `https://`, `www.`), ungrounded claim check (`guaranteed roi`, `zero risk`), and status resolution (`failed` / `warning` / `passed`). |
| `POST /api/synthesize` | `POST /api/synthesize` (or `/api/v1/synthesize`) | `backend/app/api/v1/synthesize.py` | Returns **`200`** even on LLM failure via deterministic fallback. Must include `summary`, `sections`, `caveats`, `validationOverview` (`totalSteps`, `passedChecks`, `warningsCount`), and `provider`/`model` when LLM succeeds. |

### Planned Directory & File Structure
```text
backend/
├── main.py
├── requirements.txt
└── app/
    ├── __init__.py
    ├── core/
    │   ├── __init__.py
    │   └── config.py          # Environment & provider settings
    ├── api/
    │   └── v1/
    │       ├── __init__.py
    │       └── health.py      # /health (GET, POST), /model-status (GET)
    ├── database/
    │   ├── __init__.py
    │   └── session.py         # Future DB engine/session setup
    ├── schemas/
    │   ├── __init__.py
    │   └── health.py          # Health & ModelProviderInfo schemas
    ├── services/              # Future domain logic ports (policies, model, executors)
    └── workers/               # Future async background step execution
```
