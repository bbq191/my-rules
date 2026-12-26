#!/usr/bin/env node
"use strict";

const assert = require("assert");
const { execFileSync } = require("child_process");
const fs = require("fs");
const path = require("path");
const vm = require("vm");

const root = path.join(__dirname, "..");
const scriptPath = path.join(root, "script", "yefiot-ads.js");
const snippetPath = path.join(root, "quantumultx", "rewrite", "yefiot-ads.snippet");
const overridePath = path.join(root, "stash", "override", "yefiot-ads.stoverride");
const code = fs.readFileSync(scriptPath, "utf8");
const URL_RE = "^https:\\/\\/xy\\.yefiot\\.com(?::\\d+)?\\/+yefiot\\/v1\\/getWeChatUserInfo2\\/?(?:[?#]|$)";
let passed = 0;

function run(kind, body, extra) {
  const calls = [];
  const headers = extra && Object.prototype.hasOwnProperty.call(extra, "headers")
    ? extra.headers
    : { "Content-Type": "application/json" };
  const response = { headers: headers, body: body };
  if (kind === "qx") response.statusCode = 200;
  else response.status = 200;
  vm.runInNewContext(code, {
    $response: response,
    $request: {
      url: "https://xy.yefiot.com/yefiot/v1/getWeChatUserInfo2/",
      method: "POST",
      headers: headers
    },
    $done: function (value) { calls.push(value); }
  }, { filename: "yefiot-ads.js", timeout: 1000 });
  return calls;
}

function doneBody(calls) {
  assert.strictEqual(calls.length, 1);
  const value = calls[0];
  assert.ok(value && typeof value === "object" && !Array.isArray(value));
  assert.strictEqual(Object.prototype.hasOwnProperty.call(value, "status"), false);
  assert.strictEqual(Object.prototype.hasOwnProperty.call(value, "headers"), false);
  return value.body;
}

function both(raw, extra) {
  const qx = doneBody(run("qx", raw, extra));
  const stash = doneBody(run("stash", raw, extra));
  if (typeof raw === "string" || raw == null) assert.strictEqual(qx, stash);
  return qx;
}

function check(name, fn) {
  fn();
  passed += 1;
  console.log("ok " + name);
}

function same(name, raw, extra) {
  check(name, function () { assert.strictEqual(both(raw, extra), raw); });
}

function filtered(name, input, expected) {
  check(name, function () {
    const raw = JSON.stringify(input);
    const result = both(raw);
    assert.deepStrictEqual(JSON.parse(result), expected);
    assert.strictEqual(both(result), result);
  });
}

execFileSync(process.execPath, ["--check", scriptPath], { stdio: "inherit" });
execFileSync(process.execPath, ["--check", __filename], { stdio: "inherit" });

filtered("字符串开关改为 \"0\" 并保留其他字段", {
  code: 0,
  msg: "ok",
  data: [{
    user_ad_show: "1",
    ad_show: "2",
    ad_type: "1",
    ad_prod: "0",
    token: "fake-token",
    openid: "fake-openid",
    room_id: "fake-room"
  }]
}, {
  code: 0,
  msg: "ok",
  data: [{
    user_ad_show: "0",
    ad_show: "0",
    ad_type: "0",
    ad_prod: "0",
    token: "fake-token",
    openid: "fake-openid",
    room_id: "fake-room"
  }]
});

filtered("空字符串开关保持原样", {
  data: [{ user_ad_show: "", ad_show: "0", ad_type: "", ad_prod: "0", keep: 1 }]
}, {
  data: [{ user_ad_show: "", ad_show: "0", ad_type: "", ad_prod: "0", keep: 1 }]
});

filtered("数字开关改为 0", {
  data: [{ user_ad_show: 1, ad_show: 12.5, ad_type: -1, ad_prod: 0, token: "fake-token" }]
}, {
  data: [{ user_ad_show: 0, ad_show: 0, ad_type: 0, ad_prod: 0, token: "fake-token" }]
});

filtered("布尔开关 true 改为 false", {
  data: [{ user_ad_show: true, ad_show: false, ad_type: true, ad_prod: false, keep: "x" }]
}, {
  data: [{ user_ad_show: false, ad_show: false, ad_type: false, ad_prod: false, keep: "x" }]
});

filtered("其他类型开关保持原样", {
  data: [{ user_ad_show: null, ad_show: [], ad_type: {}, ad_prod: "1" }]
}, {
  data: [{ user_ad_show: null, ad_show: [], ad_type: {}, ad_prod: "0" }]
});

filtered("到期时间早于 2099 的标准格式改为远期", {
  data: [{
    user_ad_end: "2020-01-01 00:00:00",
    user_vip_ad: "2025-06-15 12:00:00",
    openid: "fake-openid"
  }]
}, {
  data: [{
    user_ad_end: "2099-12-31 23:59:59",
    user_vip_ad: "2099-12-31 23:59:59",
    openid: "fake-openid"
  }]
});

filtered("到期时间 2098 年仍改为远期", {
  data: [{ user_ad_end: "2098-12-31 23:59:59", ad_prod: "0" }]
}, {
  data: [{ user_ad_end: "2099-12-31 23:59:59", ad_prod: "0" }]
});

same("到期时间 2099 年及以后保持原样", JSON.stringify({
  data: [{
    user_ad_end: "2099-01-01 00:00:00",
    user_vip_ad: "2100-01-01 00:00:00",
    user_ad_show: "0",
    ad_show: "0",
    ad_type: "0",
    ad_prod: "0"
  }]
}));

same("到期时间已为 2099-12-31 23:59:59 时保持原样", JSON.stringify({
  data: [{
    user_ad_end: "2099-12-31 23:59:59",
    user_vip_ad: "2099-12-31 23:59:59",
    user_ad_show: "0",
    ad_show: "0",
    ad_type: "0",
    ad_prod: "0"
  }]
}));

same("空串与非标准日期格式保持原样", JSON.stringify({
  data: [{
    user_ad_show: "0",
    ad_show: "0",
    ad_type: "0",
    ad_prod: "0",
    user_ad_end: "",
    user_vip_ad: "2099/12/31 23:59:59",
    extra1: "2025/06/15 12:00:00",
    extra2: "2025-06-15",
    extra3: "2025-06-15T12:00:00Z",
    extra4: "1700000000"
  }]
}));

check("单字段非标准日期格式与空串保持原样", function () {
  [
    "",
    "2025/06/15 12:00:00",
    "2025-06-15",
    "2025-06-15T12:00:00Z",
    "1700000000",
    123,
    null,
    true
  ].forEach(function (value) {
    const raw = JSON.stringify({
      data: [{
        user_ad_show: "0",
        ad_show: "0",
        ad_type: "0",
        ad_prod: "0",
        user_ad_end: value,
        user_vip_ad: value
      }]
    });
    assert.strictEqual(both(raw), raw, String(value));
  });
});

filtered("data 多元素与非对象混合，保留无关字段和顶层字段", {
  code: 0,
  msg: "ok",
  request_id: "fake-request-id",
  data: [
    {
      user_ad_show: "2",
      ad_show: 1,
      ad_type: true,
      ad_prod: "",
      user_ad_end: "2020-01-01 00:00:00",
      user_vip_ad: "2025-06-15 12:00:00",
      token: "fake-token",
      openid: "fake-openid",
      room_id: "fake-room"
    },
    null,
    123,
    "str",
    [],
    {
      user_ad_show: "0",
      ad_show: 0,
      ad_type: false,
      ad_prod: null,
      user_ad_end: "2099-01-01 00:00:00",
      token: "fake-token-2"
    },
    { unrelated: true }
  ]
}, {
  code: 0,
  msg: "ok",
  request_id: "fake-request-id",
  data: [
    {
      user_ad_show: "0",
      ad_show: 0,
      ad_type: false,
      ad_prod: "",
      user_ad_end: "2099-12-31 23:59:59",
      user_vip_ad: "2099-12-31 23:59:59",
      token: "fake-token",
      openid: "fake-openid",
      room_id: "fake-room"
    },
    null,
    123,
    "str",
    [],
    {
      user_ad_show: "0",
      ad_show: 0,
      ad_type: false,
      ad_prod: null,
      user_ad_end: "2099-01-01 00:00:00",
      token: "fake-token-2"
    },
    { unrelated: true }
  ]
});

check("data 含非对象元素且无对象变更时字节不变", function () {
  const raw = "{\n  \"code\": 0,\n  \"data\": [null, 123, \"str\", [], {}]\n}";
  assert.strictEqual(both(raw), raw);
});

const closedFormatted = [
  "{",
  "  \"code\": 0,",
  "  \"msg\": \"ok\",",
  "  \"data\": [",
  "    {",
  "      \"user_ad_show\": \"0\",",
  "      \"ad_show\": 0,",
  "      \"ad_type\": false,",
  "      \"ad_prod\": null,",
  "      \"user_ad_end\": \"2099-12-31 23:59:59\",",
  "      \"user_vip_ad\": \"2100-01-01 00:00:00\",",
  "      \"token\": \"fake-token\"",
  "    }",
  "  ]",
  "}"
].join("\n");

same("已关闭且已远期的格式化原文不重序列化", closedFormatted);
same("data 为空数组时字节不变", "{\n  \"code\": 0,\n  \"data\": []\n}");
same("无目标字段时字节不变", JSON.stringify({ code: 0, data: [{ token: "fake-token" }] }));

same("同级业务数字超出安全整数时整份回退", '{"data":[{"ad_show":1,"room_id":9007199254740993}]}');
same("顶层数字超出安全整数时整份回退", '{"code":9007199254740993,"data":[{"ad_show":1}]}');
same("其他数组元素数字超出安全整数时整份回退", '{"data":[{"ad_show":1},{"room_id":9007199254740993}]}');
same("嵌套业务字段数字超出安全整数时整份回退", '{"data":[{"ad_show":1,"meta":{"room_id":9007199254740993}}]}');
same("顶层嵌套数字超出安全整数时整份回退", '{"meta":{"id":9007199254740993},"data":[{"user_ad_show":"1"}]}');
same("非有限数字 1e400 时整份回退", '{"data":[{"ad_show":1,"extra":1e400}]}');
same("下溢数字 1e-400 时整份回退", '{"data":[{"ad_show":1,"extra":1e-400}]}');
same("负零数字时整份回退", '{"data":[{"ad_show":1,"extra":-0}]}');
same("非规范数字写法时整份回退", '{"data":[{"ad_show":1,"extra":1.0}]}');

check("字符串里的长数字不影响改写", function () {
  const raw = '{"data":[{"ad_show":1,"note":"9007199254740993"}]}';
  assert.deepStrictEqual(JSON.parse(both(raw)), {
    data: [{ ad_show: 0, note: "9007199254740993" }]
  });
});

check("安全数字与其他类型在改写时保持不变", function () {
  const raw = '{"data":[{"ad_show":"1","room_id":42,"ratio":1.5,"enabled":true,"name":"fake"}]}';
  assert.deepStrictEqual(JSON.parse(both(raw)), {
    data: [{ ad_show: "0", room_id: 42, ratio: 1.5, enabled: true, name: "fake" }]
  });
});

same("缺 data 时原样放行", JSON.stringify({ code: 0, msg: "ok" }));
same("data 非数组时原样放行", "{\"data\":{\"user_ad_show\":\"1\"}}");
same("未知结构时原样放行", JSON.stringify({ foo: [1], ad: "sponsored text" }));
same("非 JSON 原样放行", "<html>getWeChatUserInfo2</html>");
same("残缺 JSON 原样放行", "{");
same("JSON null 原样放行", "null");
same("顶层 JSON 数组原样放行", "[{\"user_ad_show\":\"1\"}]");
same("空字符串原样放行", "");

check("QX 与 Stash 上下文输出一致", function () {
  const raw = JSON.stringify({
    code: 0,
    data: [{
      user_ad_show: "1",
      ad_show: "1",
      ad_type: "1",
      ad_prod: "0",
      user_ad_end: "2020-01-01 00:00:00",
      user_vip_ad: "2025-06-15 12:00:00",
      token: "fake-token"
    }]
  });
  const qx = doneBody(run("qx", raw));
  const stash = doneBody(run("stash", raw));
  assert.strictEqual(qx, stash);
  assert.deepStrictEqual(JSON.parse(qx), {
    code: 0,
    data: [{
      user_ad_show: "0",
      ad_show: "0",
      ad_type: "0",
      ad_prod: "0",
      user_ad_end: "2099-12-31 23:59:59",
      user_vip_ad: "2099-12-31 23:59:59",
      token: "fake-token"
    }]
  });
});

check("请求头大小写与 null 不影响结果", function () {
  const raw = "{\"data\":[{\"user_ad_show\":\"1\",\"token\":\"fake-token\"}]}";
  const a = both(raw, { headers: { "Content-Type": "application/json" } });
  const b = both(raw, { headers: { "content-type": "text/plain" } });
  const c = both(raw, { headers: null });
  assert.strictEqual(a, b);
  assert.strictEqual(b, c);
  assert.deepStrictEqual(JSON.parse(a), { data: [{ user_ad_show: "0", token: "fake-token" }] });
});

check("没有 body 时 $done 只调用一次且为空对象", function () {
  function bare(extra) {
    const calls = [];
    vm.runInNewContext(code, Object.assign({
      $done: function (value) { calls.push(value); }
    }, extra || {}), { timeout: 1000 });
    return calls;
  }
  [bare(), bare({ $response: {} }), bare({ $response: null })].forEach(function (calls) {
    assert.strictEqual(calls.length, 1);
    assert.strictEqual(JSON.stringify(calls[0]), "{}");
  });
});

check("片段与覆写只匹配 getWeChatUserInfo2", function () {
  const snippet = fs.readFileSync(snippetPath, "utf8");
  const override = fs.readFileSync(overridePath, "utf8");
  const rules = snippet.split(/\r?\n/).filter(function (line) {
    const trimmed = line.trim();
    return trimmed && trimmed[0] !== ";" && trimmed[0] !== "#";
  });
  assert.deepStrictEqual(rules, [
    "hostname = xy.yefiot.com",
    URL_RE + " url script-response-body https://raw.githubusercontent.com/bbq191/my-rules/main/script/yefiot-ads.js"
  ]);
  assert.strictEqual(rules.join("\n").includes("*"), false);
  const matchLine = override.split(/\r?\n/).filter(function (line) {
    return line.trim().indexOf("- match:") === 0;
  });
  assert.deepStrictEqual(matchLine, ["    - match: '" + URL_RE + "'"]);
  const re = new RegExp(URL_RE);
  [
    "https://xy.yefiot.com/yefiot/v1/getWeChatUserInfo2/",
    "https://xy.yefiot.com//yefiot/v1/getWeChatUserInfo2/",
    "https://xy.yefiot.com///yefiot/v1/getWeChatUserInfo2",
    "https://xy.yefiot.com/yefiot/v1/getWeChatUserInfo2",
    "https://xy.yefiot.com/yefiot/v1/getWeChatUserInfo2?x=1",
    "https://xy.yefiot.com/yefiot/v1/getWeChatUserInfo2#frag",
    "https://xy.yefiot.com:443/yefiot/v1/getWeChatUserInfo2?x=1"
  ].forEach(function (url) { assert.ok(re.test(url), url); });
  [
    "https://xy.yefiot.com/yefiot/v1/opendoor/",
    "https://xy.yefiot.com//yefiot/v1/opendoor/",
    "https://xy.yefiot.com/yefiot/v1/getDoorList/",
    "https://xy.yefiot.com/yefiot/v1/getUserRoomList/",
    "https://xy.yefiot.com/yefiot/v1/mqttpost/",
    "https://xy.yefiot.com/yefiot/v1/openSQL/",
    "https://xy.yefiot.com/yefiot/v1/getWeChatUserInfo/",
    "https://xy.yefiot.com/yefiot/v1/getWeChatUserInfo2extra",
    "https://xy.yefiot.com/yefiot/v1/getWeChatUserInfo2/child",
    "https://xy.yefiot.com/yefiot/v1/getWeChatUserInfo2/child?x=1",
    "https://xy.yefiot.com/yefiot/v1/getWeChatUserInfo2//",
    "http://xy.yefiot.com/yefiot/v1/getWeChatUserInfo2/",
    "https://sub.xy.yefiot.com/yefiot/v1/getWeChatUserInfo2/",
    "https://xy.yefiot.com.evil/yefiot/v1/getWeChatUserInfo2/",
    "https://evil.example/yefiot/v1/getWeChatUserInfo2/",
    "https://report-online.sh.wxgateway.com/SdkReport"
  ].forEach(function (url) { assert.strictEqual(re.test(url), false, url); });
  const qx = fs.readFileSync(path.join(root, "quantumultx", "qx.conf"), "utf8");
  const stash = fs.readFileSync(path.join(root, "stash", "my.yml"), "utf8");
  assert.strictEqual(qx.includes("yefiot"), false);
  assert.strictEqual(stash.includes("yefiot"), false);
});

const yamlReport = execFileSync("python3", ["-c", [
  "import sys, yaml",
  "raw = open(sys.argv[1], encoding='utf-8').read()",
  "data = yaml.safe_load(raw)",
  "assert data['name'] == 'yefiot-ads'",
  "assert data['category'] == '去广告'",
  "assert data['http']['mitm'] == ['xy.yefiot.com']",
  "assert '#!replace' not in raw",
  "scripts = data['http']['script']",
  "assert len(scripts) == 1",
  "script = scripts[0]",
  "assert script['name'] == 'yefiot-ads'",
  "assert script['type'] == 'response'",
  "assert script['require-body'] is True",
  "assert script['binary-mode'] is False",
  "assert script['timeout'] == 10",
  "assert script['max-size'] == 1048576",
  "assert script['match'] == " + JSON.stringify(URL_RE),
  "prov = data['script-providers']['yefiot-ads']",
  "assert prov['url'] == 'https://raw.githubusercontent.com/bbq191/my-rules/main/script/yefiot-ads.js'",
  "assert prov['interval'] == 86400",
  "print('yaml-ok')"
].join("\n"), overridePath], { encoding: "utf8" });
assert.strictEqual(yamlReport.trim(), "yaml-ok");
console.log("ok Stash YAML");
console.log("passed " + passed);
