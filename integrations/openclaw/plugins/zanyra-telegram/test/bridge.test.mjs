// Run: node --test integrations/openclaw/plugins/zanyra-telegram/test/
// A fake OpenClaw "api" and a fake backend: no gateway, no network.
import assert from "node:assert/strict";
import test from "node:test";

import { createZanyraPlugin, displayName, linkCodeIn, telegramUserId, TOOL_NAMES } from "../bridge.js";

function setup({ files = {} } = {}) {
  const calls = [];
  const hooks = {};
  let factory = null;
  let options = null;
  const replies = new Map();

  const fetchImpl = async (url, init) => {
    const route = new URL(url).pathname;
    const body = init.body instanceof FormData ? Object.fromEntries(init.body.entries()) : JSON.parse(init.body);
    calls.push({ route, headers: init.headers, body });
    const [status, data] = replies.get(route) ?? [200, { echoed: route }];
    return { ok: status < 400, status, json: async () => data };
  };
  const readFile = async (file, encoding) => {
    if (String(file).endsWith("zanyra-bridge-secret.txt")) return "secret-123\n";
    if (file in files) return encoding ? files[file].toString() : files[file];
    throw new Error("ENOENT");
  };

  const plugin = createZanyraPlugin({ fetchImpl, readFile, env: { OPENCLAW_STATE_DIR: "C:/state" } });
  plugin.register({
    pluginConfig: {},
    logger: { warn() {} },
    on: (name, handler) => { hooks[name] = handler; },
    registerTool: (f, o) => { factory = f; options = o; },
  });
  const tools = (ctx) => {
    const list = factory(ctx);
    return list && Object.fromEntries(list.map((t) => [t.name, t]));
  };
  return { plugin, calls, hooks, tools, options, replies };
}

const telegramTurn = { messageChannel: "telegram", requesterSenderId: "telegram:915000001" };

test("helpers", () => {
  assert.equal(telegramUserId("telegram:915000001"), "915000001");
  assert.equal(telegramUserId("915000001"), "915000001");
  assert.equal(telegramUserId("@teacher"), null);
  assert.equal(displayName("C:/x/clinic_payments---1429b2f7-aa19-48b7-8025-3dc0549e7a4e.csv"), "clinic_payments.csv");
  assert.equal(linkCodeIn("link ZM-ABCD-EFGH"), "ZM-ABCD-EFGH");
  assert.equal(linkCodeIn("/link zm abcd efgh"), "zm abcd efgh");
  assert.equal(linkCodeIn("please analyse this"), null);
});

test("manifest, package and registration agree", async () => {
  const { plugin, options } = setup();
  const { readFile } = await import("node:fs/promises");
  const manifest = JSON.parse(await readFile(new URL("../openclaw.plugin.json", import.meta.url), "utf8"));
  assert.equal(manifest.id, plugin.id);
  assert.deepEqual(manifest.contracts.tools, TOOL_NAMES);
  assert.deepEqual(options.names, TOOL_NAMES);
  assert.equal(plugin.configSchema.safeParse({ backendUrl: "http://127.0.0.1:8041" }).success, true);
  assert.equal(plugin.configSchema.safeParse({ token: "x" }).success, false);
});

test("tools exist only in a Telegram turn with a trusted sender", () => {
  const { tools } = setup();
  assert.equal(tools({ messageChannel: "webchat", requesterSenderId: "1" }), null);
  assert.equal(tools({ messageChannel: "telegram" }), null);
  assert.deepEqual(Object.keys(tools(telegramTurn)), TOOL_NAMES);
  // No tool lets the AI say who the user is or where to send things.
  for (const tool of Object.values(tools(telegramTurn))) {
    for (const name of Object.keys(tool.parameters.properties)) {
      assert.doesNotMatch(name, /user|chat|owner|sender|path|url/i, `${tool.name}.${name}`);
    }
  }
});

test("the sender id comes from the context, not from the arguments", async () => {
  const { tools, calls } = setup();
  const result = await tools(telegramTurn).zanyra_use_project.execute("call-1", { project: "Demo Clinic" });
  assert.equal(result.details.ok, true);
  assert.equal(calls[0].route, "/telegram/projects/select");
  assert.equal(calls[0].body.telegram_user_id, "915000001");
  assert.equal(calls[0].headers["X-Zanyra-Bridge-Secret"], "secret-123");
});

test("only files this sender sent can be saved", async () => {
  const staged = "C:/state/media/inbound/clinic_payments---1429b2f7-aa19-48b7-8025-3dc0549e7a4e.csv";
  const { tools, hooks, calls } = setup({ files: { [staged]: Buffer.from("visit_id,service\n") } });
  const turn = tools(telegramTurn);

  let result = await turn.zanyra_save_dataset.execute("call-1", {});
  assert.equal(result.details.ok, false);
  assert.match(result.details.error, /No file from you/);

  // Another person's file does not count for this sender.
  await hooks.message_received(
    { senderId: "915000002", messageId: "40", content: "", media: [{ path: staged }] },
    { channelId: "telegram" },
  );
  result = await turn.zanyra_save_dataset.execute("call-2", {});
  assert.equal(result.details.ok, false);

  await hooks.message_received(
    { senderId: "915000001", messageId: "41", content: "", media: [{ path: staged }] },
    { channelId: "telegram" },
  );
  result = await turn.zanyra_save_dataset.execute("call-3", {});
  assert.equal(result.details.ok, true);
  const upload = calls.find((c) => c.route === "/telegram/datasets");
  assert.equal(upload.body.telegram_user_id, "915000001");
  assert.equal(upload.body.event_key, "tg-915000001-41");
  assert.equal(upload.body.file.name, "clinic_payments.csv");
});

test("the same message gives the same event key; analyse passes the columns", async () => {
  const { tools, hooks, calls } = setup();
  await hooks.message_received({ senderId: "915000001", messageId: "42", content: "Show total payments by service" },
    { channelId: "telegram" });
  const turn = tools(telegramTurn);
  await turn.zanyra_analyse.execute("c1", { value_column: "amount_paid_ngn", category_column: "service" });
  await turn.zanyra_analyse.execute("c2", { value_column: "amount_paid_ngn", category_column: "service" });
  const runs = calls.filter((c) => c.route === "/telegram/analyses");
  assert.equal(runs.length, 2);
  assert.equal(runs[0].body.event_key, "tg-915000001-42");
  assert.equal(runs[0].body.event_key, runs[1].body.event_key);
  assert.equal(runs[0].body.value_column, "amount_paid_ngn");
  // The chat message itself was logged for the dashboard.
  assert.equal(calls[0].route, "/telegram/messages");
  assert.equal(calls[0].body.direction, "in");
});

test("link codes are handled by the hook, never logged, never sent to the AI", async () => {
  const { hooks, calls, replies } = setup();
  replies.set("/telegram/link", [200, { reply: "Connected. This chat now works as t***@example.com." }]);
  await hooks.message_received({ senderId: "915000001", messageId: "43", content: "link ZM-ABCD-EFGH" },
    { channelId: "telegram" });
  assert.equal(calls.length, 0);
  const result = await hooks.before_dispatch(
    { channel: "telegram", senderId: "915000001", content: "link ZM-ABCD-EFGH" }, {},
  );
  assert.deepEqual(result, { handled: true, text: "Connected. This chat now works as t***@example.com." });
  assert.equal(calls[0].body.code, "ZM-ABCD-EFGH");
  assert.equal(calls[0].body.telegram_user_id, "915000001");
  // Ordinary messages go to the agent as usual.
  assert.equal(await hooks.before_dispatch({ channel: "telegram", senderId: "915000001", content: "hello" }, {}), undefined);
  // Groups are never linked.
  assert.equal(await hooks.before_dispatch({ channel: "telegram", isGroup: true, content: "link ZM-ABCD-EFGH" }, {}), undefined);
});

test("backend errors and a stopped backend become plain sentences", async () => {
  const { tools, replies } = setup();
  replies.set("/telegram/context", [403, { detail: "This Telegram account is not connected." }]);
  let result = await tools(telegramTurn).zanyra_whoami.execute("c1", {});
  assert.deepEqual(result.details, { ok: false, error: "This Telegram account is not connected.", status: 403 });

  const stopped = createZanyraPlugin({
    fetchImpl: async () => { throw new TypeError("fetch failed"); },
    readFile: async () => "secret",
    env: {},
  });
  let factory;
  stopped.register({ pluginConfig: {}, on() {}, registerTool: (f) => { factory = f; } });
  result = await factory(telegramTurn)[0].execute("c2", {});
  assert.match(result.details.error, /backend is not running/);
});

test("outbound replies are logged for the private chat", async () => {
  const { hooks, calls } = setup();
  await hooks.message_sent({ to: "915000001", content: "Total amount_paid_ngn: NGN 60,000.", success: true, messageId: "77" },
    { channelId: "telegram" });
  await hooks.message_sent({ to: "915000001", content: "x", success: false }, { channelId: "telegram" });
  assert.equal(calls.length, 1);
  assert.deepEqual(calls[0].body, {
    telegram_user_id: "915000001", direction: "out", text: "Total amount_paid_ngn: NGN 60,000.", message_id: 77,
  });
});
