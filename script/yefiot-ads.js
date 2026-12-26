/**
 * 门禁小程序（xy.yefiot.com）广告字段响应过滤。Quantumult X 与 Stash 共用。
 *
 * 调用方只应匹配 https://xy.yefiot.com/yefiot/v1/getWeChatUserInfo2。
 * 仅处理合法 JSON 普通对象且 data 为数组的响应，遍历 data 中每个普通对象元素：
 * 开关与类型字段 user_ad_show、ad_show、ad_type、ad_prod 仅按原类型改为关闭态；
 * 到期时间字段 user_ad_end、user_vip_ad 仅把早于 2099 年的标准时间字符串改为远期时间。
 * 其他同级字段（登录凭据、身份、门禁业务）与顶层字段不改。
 * 无变更时返回原文字节；非 JSON、残缺 JSON、未知结构、无法无损回写的数字或异常时安全回退。
 * 不发请求，不写存储。未在真机验证。
 */
(function () {
  "use strict";

  var FLAG_FIELDS = ["user_ad_show", "ad_show", "ad_type", "ad_prod"];
  var TIME_FIELDS = ["user_ad_end", "user_vip_ad"];
  var DATETIME_RE = /^(\d{4})-\d{2}-\d{2} \d{2}:\d{2}:\d{2}$/;
  var FAR_FUTURE = "2099-12-31 23:59:59";

  function isPlainObject(value) {
    return value !== null && typeof value === "object" && !Array.isArray(value);
  }

  function hasOwn(obj, key) {
    return Object.prototype.hasOwnProperty.call(obj, key);
  }

  function copyItem(item) {
    var out = Object.create(null);
    var keys = Object.keys(item);
    for (var i = 0; i < keys.length; i++) out[keys[i]] = item[keys[i]];
    return out;
  }

  function rewriteFlag(value) {
    if (typeof value === "string" && value !== "" && value !== "0") return { changed: true, value: "0" };
    if (typeof value === "number" && isFinite(value) && value !== 0) return { changed: true, value: 0 };
    if (value === true) return { changed: true, value: false };
    return { changed: false, value: value };
  }

  function rewriteTime(value) {
    var match;
    if (typeof value !== "string") return { changed: false, value: value };
    match = DATETIME_RE.exec(value);
    if (!match) return { changed: false, value: value };
    if (parseInt(match[1], 10) >= 2099) return { changed: false, value: value };
    return { changed: true, value: FAR_FUTURE };
  }

  function rawHasUnsafeNumber(raw) {
    var i = 0;
    var len = raw.length;
    var ch, start, token, value;
    var inString = false;
    var escaped = false;
    while (i < len) {
      ch = raw.charAt(i);
      if (inString) {
        if (escaped) escaped = false;
        else if (ch === "\\") escaped = true;
        else if (ch === "\"") inString = false;
        i += 1;
        continue;
      }
      if (ch === "\"") {
        inString = true;
        i += 1;
        continue;
      }
      if (ch === "-" || (ch >= "0" && ch <= "9")) {
        start = i;
        i += 1;
        while (i < len) {
          ch = raw.charAt(i);
          if ((ch >= "0" && ch <= "9") || ch === "." || ch === "e" || ch === "E" || ch === "+" || ch === "-") i += 1;
          else break;
        }
        token = raw.slice(start, i);
        value = Number(token);
        if (JSON.stringify(value) !== token) return true;
        continue;
      }
      i += 1;
    }
    return false;
  }

  function rewriteItem(item) {
    var changed = false;
    var out = null;
    var keys, i, key, result;
    if (!isPlainObject(item)) return { changed: false, value: item };
    keys = Object.keys(item);
    for (i = 0; i < FLAG_FIELDS.length; i++) {
      key = FLAG_FIELDS[i];
      if (!hasOwn(item, key)) continue;
      result = rewriteFlag(item[key]);
      if (!result.changed) continue;
      if (out === null) out = copyItem(item);
      out[key] = result.value;
      changed = true;
    }
    for (i = 0; i < TIME_FIELDS.length; i++) {
      key = TIME_FIELDS[i];
      if (!hasOwn(item, key)) continue;
      result = rewriteTime(item[key]);
      if (!result.changed) continue;
      if (out === null) out = copyItem(item);
      out[key] = result.value;
      changed = true;
    }
    return { changed: changed, value: changed ? out : item };
  }

  function filterYefiotAdBody(raw) {
    var root, data, nextData, changed, i, result, out, rootKeys;
    if (typeof raw !== "string" || raw.length === 0) return raw;
    try {
      root = JSON.parse(raw);
    } catch (parseError) {
      return raw;
    }
    if (!isPlainObject(root) || !hasOwn(root, "data") || !Array.isArray(root.data)) return raw;
    data = root.data;
    nextData = [];
    changed = false;
    for (i = 0; i < data.length; i++) {
      result = rewriteItem(data[i]);
      nextData.push(result.value);
      if (result.changed) changed = true;
    }
    if (!changed) return raw;
    try {
      if (rawHasUnsafeNumber(raw)) return raw;
      out = Object.create(null);
      rootKeys = Object.keys(root);
      for (i = 0; i < rootKeys.length; i++) out[rootKeys[i]] = root[rootKeys[i]];
      out.data = nextData;
      return JSON.stringify(out);
    } catch (stringifyError) {
      return raw;
    }
  }

  var body;
  var hasBody = false;
  try {
    if (typeof $response !== "undefined" && $response !== null &&
        typeof $response === "object" && hasOwn($response, "body")) {
      body = $response.body;
      hasBody = true;
    }
  } catch (responseError) {
    hasBody = false;
  }
  if (!hasBody) {
    if (typeof $done === "function") $done({});
    return;
  }
  var result;
  try {
    result = filterYefiotAdBody(body);
  } catch (filterError) {
    result = body;
  }
  if (typeof $done === "function") $done({ body: result });
})();
