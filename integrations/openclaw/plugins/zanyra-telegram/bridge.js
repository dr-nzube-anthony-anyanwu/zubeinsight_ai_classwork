// ZANYRA Mini, Week 11: the OpenClaw side of the Telegram Analytics Assistant.
//
// This plugin runs INSIDE the OpenClaw gateway. It gives the agent seven
// tools (zanyra_*) and watches Telegram messages with three hooks. It never
// calculates anything: every tool is one call to the FastAPI backend.
//
// The security idea of the week:
//   * WHO is asking comes from OpenClaw's trusted context
//     (toolContext.requesterSenderId, or the hook event's senderId). The AI
//     cannot change it: no tool has a "user" or "chat id" parameter.
//   * Files come only from attachments this same sender sent (recorded by the
//     message_received hook). The AI cannot point at a path on the computer.
//   * "link ZM-XXXX-XXXX" is handled by a hook BEFORE the AI sees it, so the
//     AI is never part of connecting an account.
//   * Every backend call carries X-Zanyra-Bridge-Secret, a random secret
//     read from this computer, so other programs cannot pretend to be us.
import { readFile as fsReadFile } from "node:fs/promises";
import path from "node:path";

export const PLUGIN_ID = "zanyra-telegram";
export const TOOL_NAMES = [
  "zanyra_whoami",
  "zanyra_use_project",
  "zanyra_save_dataset",
  "zanyra_analyse",
  "zanyra_analysis_status",
  "zanyra_send_report",
  "zanyra_disconnect",
];

const MAX_FILE_BYTES = 5 * 1024 * 1024;
const ACCEPTED = new Set([".csv", ".xlsx"]);
const FILES_REMEMBERED = 5;
const REQUEST_TIMEOUT_MS = 240_000;
// "link ZM-ABCD-EFGH" (case, spaces and dashes do not matter).
const LINK_PATTERN = /(?:^|\s)\/?link\s+(zm[-\s]?[a-z0-9]{4}[-\s]?[a-z0-9]{4})\s*$/i;

// "915162337" or "telegram:915162337" -> "915162337". Anything else -> null.
export function telegramUserId(raw) {
  if (raw === undefined || raw === null) return null;
  const text = String(raw).trim().replace(/^telegram:/i, "");
  return /^[0-9]{1,20}$/.test(text) ? text : null;
}

// OpenClaw stages "clinic_payments.csv" as "clinic_payments---<uuid>.csv".
export function displayName(stagedPath) {
  const base = path.basename(stagedPath);
  return base.replace(/---[0-9a-f-]{36}(?=\.[^.]+$)/i, "");
}

export function linkCodeIn(text) {
  const match = LINK_PATTERN.exec((text ?? "").slice(-80));
  return match ? match[1] : null;
}

function defaultStateDir(env) {
  if (env.OPENCLAW_STATE_DIR) return env.OPENCLAW_STATE_DIR;
  const local = env.LOCALAPPDATA ?? path.join(env.HOME ?? env.USERPROFILE ?? ".", ".local");
  return path.join(local, "zanyra-mini", "openclaw", "state");
}

const configJsonSchema = {
  type: "object",
  additionalProperties: false,
  properties: {
    backendUrl: { type: "string", description: "The FastAPI backend, default http://127.0.0.1:8041" },
    bridgeSecretFile: { type: "string", description: "File holding the shared bridge secret" },
  },
};

const configSchema = {
  jsonSchema: configJsonSchema,
  safeParse(value) {
    if (value === undefined) return { success: true, data: {} };
    const fail = (message) => ({ success: false, error: { issues: [{ path: [], message }] } });
    if (!value || typeof value !== "object" || Array.isArray(value)) return fail("expected a config object");
    for (const [key, item] of Object.entries(value)) {
      if (!(key in configJsonSchema.properties)) return fail(`unknown setting: ${key}`);
      if (typeof item !== "string") return fail(`${key} must be text`);
    }
    return { success: true, data: value };
  },
};

function asText(payload) {
  return { content: [{ type: "text", text: JSON.stringify(payload, null, 2) }], details: payload };
}

export function createZanyraPlugin({ fetchImpl = globalThis.fetch, readFile = fsReadFile, env = process.env } = {}) {
  return {
    id: PLUGIN_ID,
    name: "ZANYRA Mini Telegram Assistant",
    description: "Week 11: Telegram -> OpenClaw -> ZANYRA Mini backend -> saved analysis -> PDF in Telegram.",
    configSchema,
    register(api) {
      const settings = api.pluginConfig ?? {};
      const backendUrl = (settings.backendUrl ?? "http://127.0.0.1:8041").replace(/\/+$/, "");
      const secretFile = settings.bridgeSecretFile ?? path.join(defaultStateDir(env), "zanyra-bridge-secret.txt");
      const log = api.logger ?? console;

      // Per Telegram sender: the last message id and the last few staged
      // files. Filled ONLY by the trusted message_received hook. After a
      // gateway restart it is empty, and the person simply sends the file again;
      // the saved datasets themselves are in the database.
      const recent = new Map();

      async function call(route, body) {
        let secret;
        try {
          secret = (await readFile(secretFile, "utf8")).trim();
        } catch {
          return { ok: false, error: "The Telegram bridge is not set up on this computer. Run integrations\\openclaw\\install-week11-plugin.ps1." };
        }
        const isForm = typeof FormData !== "undefined" && body instanceof FormData;
        let response;
        try {
          response = await fetchImpl(`${backendUrl}${route}`, {
            method: "POST",
            headers: isForm
              ? { "X-Zanyra-Bridge-Secret": secret }
              : { "X-Zanyra-Bridge-Secret": secret, "Content-Type": "application/json" },
            body: isForm ? body : JSON.stringify(body),
            signal: AbortSignal.timeout(REQUEST_TIMEOUT_MS),
          });
        } catch {
          return {
            ok: false,
            error: `The ZANYRA Mini backend is not running at ${backendUrl}. Start it on the computer with .\\start-backend.ps1, then try again.`,
          };
        }
        let data = null;
        try {
          data = await response.json();
        } catch {
          // not JSON
        }
        if (response.ok) return { ok: true, result: data };
        const detail = data?.detail;
        const error = typeof detail === "string"
          ? detail
          : Array.isArray(detail)
            ? detail.map((item) => `${(item.loc ?? []).filter((p) => p !== "body").join(".")}: ${item.msg}`).join("; ")
            : `The backend returned an error (${response.status}).`;
        return { ok: false, error, status: response.status };
      }

      function remember(sender, event) {
        const entry = recent.get(sender) ?? { messageId: null, files: [] };
        if (event.messageId !== undefined && event.messageId !== null) entry.messageId = String(event.messageId);
        for (const fact of event.media ?? []) {
          if (!fact?.path) continue;
          entry.files.unshift({
            path: fact.path,
            name: displayName(fact.path),
            messageId: String(fact.messageId ?? event.messageId ?? ""),
          });
        }
        entry.files = entry.files.slice(0, FILES_REMEMBERED);
        recent.set(sender, entry);
      }

      // ---- hooks ---------------------------------------------------------

      api.on("message_received", async (event, ctx) => {
        if ((ctx?.channelId ?? event.channel) !== "telegram") return;
        const sender = telegramUserId(event.senderId ?? ctx?.senderId);
        if (!sender) return;
        remember(sender, event);
        const text = (event.content ?? "").trim();
        // The link code is never written into any log.
        if (text && !linkCodeIn(text)) {
          const messageId = Number.parseInt(event.messageId, 10);
          await call("/telegram/messages", {
            telegram_user_id: sender, direction: "in", text: text.slice(0, 4000),
            message_id: Number.isFinite(messageId) ? messageId : null,
          });
        }
      });

      api.on("before_dispatch", async (event, ctx) => {
        if ((event.channel ?? ctx?.channelId) !== "telegram" || event.isGroup) return undefined;
        const code = linkCodeIn(event.body ?? event.content);
        if (!code) return undefined;
        const sender = telegramUserId(event.senderId ?? ctx?.senderId);
        if (!sender) return { handled: true, text: "Could not read your Telegram id, so nothing was linked." };
        const result = await call("/telegram/link", {
          telegram_user_id: sender,
          code,
          telegram_username: event.metadata?.senderUsername ?? null,
        });
        return { handled: true, text: result.ok ? result.result.reply : `Could not connect: ${result.error}` };
      });

      api.on("message_sent", async (event, ctx) => {
        if (ctx?.channelId !== "telegram" || !event.success) return;
        // In a private chat, the chat id IS the person's Telegram id.
        const chat = telegramUserId(event.to);
        const text = (event.content ?? "").trim();
        if (!chat || !text) return;
        const messageId = Number.parseInt(event.messageId, 10);
        await call("/telegram/messages", {
          telegram_user_id: chat, direction: "out", text: text.slice(0, 4000),
          message_id: Number.isFinite(messageId) ? messageId : null,
        });
      });

      // ---- tools -----------------------------------------------------------

      api.registerTool((toolContext) => buildTools(toolContext), { names: TOOL_NAMES });

      function buildTools(toolContext) {
        // Only in a Telegram conversation, and only with a trusted sender.
        if (toolContext?.messageChannel !== "telegram") return null;
        const sender = telegramUserId(toolContext.requesterSenderId);
        if (!sender) return null;

        const eventKey = (toolCallId) => {
          const messageId = recent.get(sender)?.messageId;
          return messageId ? `tg-${sender}-${messageId}` : `call-${toolCallId}`;
        };
        const progress = async (text) => {
          try {
            await toolContext.delivery?.send({ text });
          } catch (error) {
            log.warn?.(`[${PLUGIN_ID}] progress message not sent: ${error?.message ?? error}`);
          }
        };
        const tool = (name, description, properties, required, run) => ({
          name,
          label: name,
          description,
          parameters: { type: "object", additionalProperties: false, properties, required },
          async execute(toolCallId, params) {
            return asText(await run(params ?? {}, toolCallId));
          },
        });

        return [
          tool(
            "zanyra_whoami",
            "Which ZANYRA Mini account this Telegram chat is connected to, its projects, the selected project and recent datasets. Call this first when unsure.",
            {}, [],
            () => call("/telegram/context", { telegram_user_id: sender }),
          ),
          tool(
            "zanyra_use_project",
            "Select one of the user's projects by exact name or id. Set create=true only when the user asked to create a new project.",
            {
              project: { type: "string", minLength: 1, maxLength: 100, description: "Project name or id" },
              create: { type: "boolean", description: "Create it if no project has this name" },
            },
            ["project"],
            (p) => call("/telegram/projects/select", { telegram_user_id: sender, project: p.project, create: p.create === true }),
          ),
          tool(
            "zanyra_save_dataset",
            "Save a CSV/XLSX file the user sent in this chat into the selected project. attachment 1 = the most recent file (default).",
            { attachment: { type: "integer", minimum: 1, maximum: FILES_REMEMBERED, description: "1 = newest file" } },
            [],
            async (p, toolCallId) => {
              const files = recent.get(sender)?.files ?? [];
              const file = files[(p.attachment ?? 1) - 1];
              if (!file) {
                return { ok: false, error: "No file from you has arrived since the assistant started. Send the CSV as a document (paperclip -> File), then ask again." };
              }
              if (!ACCEPTED.has(path.extname(file.name).toLowerCase())) {
                return { ok: false, error: `${file.name} is not a .csv or .xlsx file. Only those are accepted (5 MB maximum).` };
              }
              let bytes;
              try {
                bytes = await readFile(file.path);
              } catch {
                return { ok: false, error: "That attachment is no longer on the computer. Send the file again." };
              }
              if (bytes.length > MAX_FILE_BYTES) {
                return { ok: false, error: `${file.name} is larger than 5 MB. Send a smaller file.` };
              }
              const form = new FormData();
              form.append("telegram_user_id", sender);
              form.append("event_key", file.messageId ? `tg-${sender}-${file.messageId}` : `call-${toolCallId}`);
              form.append("file", new Blob([bytes]), file.name);
              return call("/telegram/datasets", form);
            },
          ),
          tool(
            "zanyra_analyse",
            "Run the saved analysis on the selected dataset (or dataset_id). value_column must be a number column from the dataset. Only pass a date_column that exists; never invent one. Set run_again=true only when the user explicitly asks to run it again.",
            {
              value_column: { type: "string", minLength: 1, maxLength: 100 },
              category_column: { type: "string", maxLength: 100 },
              date_column: { type: "string", maxLength: 100 },
              currency: { type: "string", minLength: 1, maxLength: 10, description: "Only if the user or column name states it, e.g. NGN" },
              remove_duplicates: { type: "boolean", description: "Only after the user decided" },
              dataset_id: { type: "string", description: "Omit to use the dataset selected in this chat" },
              run_again: { type: "boolean" },
            },
            ["value_column"],
            async (p, toolCallId) => {
              await progress("Working on it: running the analysis on the ZANYRA Mini backend…");
              return call("/telegram/analyses", { telegram_user_id: sender, event_key: eventKey(toolCallId), ...p });
            },
          ),
          tool(
            "zanyra_analysis_status",
            "Look up a saved analysis by its reference (A-xxxxxxxx) or id. Returns its status and saved summary.",
            { analysis: { type: "string", minLength: 6, maxLength: 40 } },
            ["analysis"],
            (p) => call("/telegram/analyses/status", { telegram_user_id: sender, analysis: p.analysis }),
          ),
          tool(
            "zanyra_send_report",
            "Send the PDF report of a completed analysis into this chat (the backend makes it first if needed). Set send_again=true only when the user asks to send it again.",
            {
              analysis: { type: "string", minLength: 6, maxLength: 40, description: "Reference A-xxxxxxxx or id" },
              send_again: { type: "boolean" },
              use_ai: { type: "boolean", description: "Default true: AI wording checked by code" },
            },
            ["analysis"],
            async (p, toolCallId) => {
              await progress("Preparing the PDF report…");
              return call("/telegram/reports/deliver", {
                telegram_user_id: sender, event_key: eventKey(toolCallId), ...p,
              });
            },
          ),
          tool(
            "zanyra_disconnect",
            "Disconnect this Telegram chat from the user's ZANYRA Mini account. Only when the user clearly asks to disconnect or unlink.",
            {}, [],
            () => call("/telegram/unlink", { telegram_user_id: sender }),
          ),
        ];
      }
    },
  };
}
