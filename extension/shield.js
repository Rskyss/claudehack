// Claude 智能分网站美区环境护盾 v2.5.0
// 仅在 Claude 全系、Muse/Meta AI 全系、Google 账号/Gmail/搜索、Stripe 支付收银台、验真检测页及其内嵌组件中生效，日常浏览其他网站零触发
(function () {
  "use strict";

  const PROTECTED_DOMAINS = [
    "claude.ai", "claude.com", "anthropic.com", "claudeusercontent.com",
    "claudemcpclient.com", "claudemcpcontent.com", "anthropic.statuspage.io",
    "google.com", "gmail.com", "googlemail.com", "accounts.youtube.com", "withgoogle.com",
    "stripe.com", "stripe.network", "stripecdn.com", "link.com", "withpersona.com",
    "muse.ai", "meta.ai", "meta.com", "metaaivm.com", "metaaiusercontent.com",
    "ecto1usercontent.com", "meta-agents-apps.workers.dev", "facebook.com", "instagram.com",
    "ippure.com", "ipin.io", "ipinfo.io", "ipinfo.cv", "ipapi.co", "ipip.net",
    "ipify.org", "icanhazip.com", "ip.sb", "net.coffee", "ipkk.com", "ipchaxun.net",
    "123169.xyz", "999831.xyz", "ip138.com", "ping0.cc", "scamalytics.com",
    "whoer.net", "browserleaks.com", "browserleaks.net", "browserleaks.org", "creepjs.com"
  ];

  const EXCLUDED_DOMAINS = [
    "dl.google.com", "drive.google.com", "docs.google.com",
    "photos.google.com", "takeout.google.com", "translate.google.com",
    "update.googleapis.com", "storage.googleapis.com",
    "commondatastorage.googleapis.com", "translate.googleapis.com"
  ];

  function extractHostname(urlOrOrigin) {
    if (!urlOrOrigin || typeof urlOrOrigin !== "string") return "";
    let s = urlOrOrigin.trim();
    if (!s || s === "null" || s.indexOf("about:") === 0 || s.indexOf("data:") === 0) return "";
    if (s.indexOf("blob:") === 0) s = s.slice(5);
    try {
      const host = new URL(s).hostname.toLowerCase().replace(/\.+$/, "");
      return host;
    } catch (_) {
      return "";
    }
  }

  function matchDomainList(host, list) {
    for (let i = 0; i < list.length; i++) {
      const d = list[i];
      if (host === d || host.endsWith("." + d)) return true;
    }
    return false;
  }

  function isProtectedHost(host) {
    if (!host) return false;
    if (matchDomainList(host, EXCLUDED_DOMAINS)) return false;
    return matchDomainList(host, PROTECTED_DOMAINS);
  }

  function resolveTopHostname(win) {
    try {
      const loc = win.location;
      if (win === win.top) {
        let host = (loc && loc.hostname ? loc.hostname : "").toLowerCase().replace(/\.+$/, "");
        if (!host) host = extractHostname(win.origin) || extractHostname(loc && loc.href);
        return host;
      }
      // 处于嵌套 iframe 时，优先从最顶层 ancestorOrigins 读取主站域名
      if (loc && loc.ancestorOrigins && loc.ancestorOrigins.length > 0) {
        for (let i = loc.ancestorOrigins.length - 1; i >= 0; i--) {
          const ancestorHost = extractHostname(loc.ancestorOrigins[i]);
          if (ancestorHost) return ancestorHost;
        }
      }
      // 兜底：同源尝试读取顶层域名，跨域则回退到 referrer
      try {
        const topHost = (win.top && win.top.location && win.top.location.hostname ? win.top.location.hostname : "").toLowerCase().replace(/\.+$/, "");
        if (topHost) return topHost;
      } catch (_) {}
      return extractHostname(win.document && win.document.referrer);
    } catch (_) {
      return "";
    }
  }

  // 非受保护主站（及其内嵌的任何第三方组件）直接退出，零介入、零修改
  if (!isProtectedHost(resolveTopHostname(window))) {
    return;
  }

  const TARGET_TZ = "America/New_York";
  const TARGET_LOCALE = "en-US";

  // 记录已完成保护注入的窗口对象，确保同源动态空白 iframe 幂等零重复执行
  const patchedRealms = new WeakSet();

  const CJK_FONT_RE = /(PingFang|Hiragino\s*Sans\s*GB|STHeiti|Heiti\s*SC|Heiti\s*TC|STSong|Songti|STKaiti|Kaiti|STFangsong|FangSong|Microsoft\s*YaHei|YaHei|Microsoft\s*JhengHei|SimSun|NSimSun|SimHei|KaiTi|DengXian|YouYuan|LiSu|STCaiyun|STHupo|STLiti|STXinwei|STXingkai|STZhongsong|FZShuTi|FZYaoTi|HarmonyOS|MiSans|Alibaba|Source\s*Han|Noto\s*Sans\s*CJK|Noto\s*Sans\s*SC|Noto\s*Sans\s*TC|Noto\s*Serif\s*CJK|Noto\s*Serif\s*SC|WenQuanYi|Yuanti|Baoli|Libian|Wawati|Weibei|Xingkai|Yuppy|Lantinghei|Hanzipen|Klee|BiauKai|Apple\s*LiGothic|Apple\s*LiSung|PMingLiU|MingLiU|DFKai-SB)/i;
  const CJK_VOICE_LANG_RE = /^(zh|cmn|yue|wuu)\b/i;
  const CJK_VOICE_NAME_RE = /(Tingting|Ting-Ting|Sinji|Sin-ji|Meijia|Mei-Jia|Yu-shu|Li-mu|Tian-Tian|Putonghua|Cantonese|Chinese|普通话|粤语|國語)/i;

  function sanitizeFontString(fontVal) {
    if (typeof fontVal !== "string" || !CJK_FONT_RE.test(fontVal)) {
      return fontVal;
    }
    const sizeMatch = fontVal.match(/^(.*?\b\d+(?:\.\d+)?(?:px|pt|em|rem|%|vh|vw)\b(?:\s*\/\s*[\d.]+(?:px|pt|em|rem|%)?)?\s+)(.+)$/i);
    if (!sizeMatch) {
      return fontVal;
    }
    const prefix = sizeMatch[1];
    const families = sizeMatch[2]
      .split(",")
      .map(function (f) { return f.trim(); })
      .filter(function (f) {
        const clean = f.replace(/^['"]+|['"]+$/g, "");
        return !CJK_FONT_RE.test(clean);
      });
    if (families.length === 0) {
      families.push("sans-serif");
    }
    return prefix + families.join(", ");
  }

  // Worker 后台线程前导环境对齐脚本（与主线程保持相同的美东时区与美式英语配置）
  const WORKER_BOOTSTRAP_CODE = "(" + function () {
    "use strict";
    try {
      const TZ = "America/New_York";
      const LOC = "en-US";
      const LANGS = Object.freeze(["en-US", "en"]);
      const OrigIntl = self.Intl;
      const OrigDTF = OrigIntl && OrigIntl.DateTimeFormat;
      const OrigDate = self.Date;
      const OrigObject = self.Object || Object;
      const navProto = (self.Navigator && self.Navigator.prototype) || (self.WorkerNavigator && self.WorkerNavigator.prototype);
      if (navProto) {
        OrigObject.defineProperty(navProto, "language", { get: function () { return LOC; }, configurable: true });
        OrigObject.defineProperty(navProto, "languages", { get: function () { return LANGS; }, configurable: true });
      }
      if (OrigDTF) {
        const WrappedDTF = function DateTimeFormat(locales, options) {
          const loc = (locales === undefined) ? LOC : locales;
          let opts = options;
          if (opts === undefined) {
            opts = { timeZone: TZ };
          } else if (opts && typeof opts === "object" && opts.timeZone === undefined) {
            opts = OrigObject.create(opts);
            opts.timeZone = TZ;
          }
          return new.target ? Reflect.construct(OrigDTF, [loc, opts], new.target) : OrigDTF(loc, opts);
        };
        WrappedDTF.prototype = OrigDTF.prototype;
        OrigObject.setPrototypeOf(WrappedDTF, OrigDTF);
        if (typeof OrigDTF.supportedLocalesOf === "function") {
          WrappedDTF.supportedLocalesOf = OrigDTF.supportedLocalesOf.bind(OrigDTF);
        }
        OrigIntl.DateTimeFormat = WrappedDTF;

        ["NumberFormat", "Collator", "PluralRules", "RelativeTimeFormat", "ListFormat"].forEach(function (name) {
          const Orig = OrigIntl[name];
          if (typeof Orig !== "function") return;
          const Wrapped = function (locales, options) {
            const loc = (locales === undefined) ? LOC : locales;
            return new.target ? Reflect.construct(Orig, [loc, options], new.target) : Orig(loc, options);
          };
          Wrapped.prototype = Orig.prototype;
          OrigObject.setPrototypeOf(Wrapped, Orig);
          if (typeof Orig.supportedLocalesOf === "function") {
            Wrapped.supportedLocalesOf = Orig.supportedLocalesOf.bind(Orig);
          }
          OrigIntl[name] = Wrapped;
        });
      }
      if (OrigDTF && OrigDate) {
        const offsetFmt = new OrigDTF("en-US", { timeZone: TZ, timeZoneName: "shortOffset" });
        const longTzFmt = new OrigDTF("en-US", { timeZone: TZ, timeZoneName: "long" });
        const partsFmt = new OrigDTF("en-US", {
          timeZone: TZ,
          weekday: "short",
          year: "numeric",
          month: "short",
          day: "2-digit",
          hour: "2-digit",
          minute: "2-digit",
          second: "2-digit",
          hour12: false
        });
        const calcOffset = function (d) {
          const ms = OrigDate.prototype.getTime.call(d);
          if (Number.isNaN(ms)) return NaN;
          const parts = offsetFmt.formatToParts(d);
          for (let i = 0; i < parts.length; i++) {
            if (parts[i].type === "timeZoneName") {
              const m = parts[i].value.match(/GMT([+-])(\d+)(?::(\d+))?/);
              if (m) {
                const sign = m[1] === "-" ? 1 : -1;
                return sign * ((parseInt(m[2], 10) || 0) * 60 + (parseInt(m[3] || "0", 10) || 0));
              }
            }
          }
          return 300;
        };
        const getFakeUtc = function (d) {
          const off = calcOffset(d);
          if (Number.isNaN(off)) return null;
          return new OrigDate(OrigDate.prototype.getTime.call(d) - off * 60000);
        };
        const formatStrings = function (d) {
          const off = calcOffset(d);
          if (Number.isNaN(off)) return { dateStr: "Invalid Date", timeStr: "Invalid Date", fullStr: "Invalid Date" };
          const map = {};
          partsFmt.formatToParts(d).forEach(function (p) { map[p.type] = p.value; });
          const hour = map.hour === "24" ? "00" : map.hour;
          const sign = off <= 0 ? "+" : "-";
          const abs = Math.abs(off);
          const hh = String(Math.floor(abs / 60)).padStart(2, "0");
          const mm = String(abs % 60).padStart(2, "0");
          let tzLong = "Eastern Standard Time";
          longTzFmt.formatToParts(d).forEach(function (p) {
            if (p.type === "timeZoneName") tzLong = p.value;
          });
          const datePart = map.weekday + " " + map.month + " " + map.day + " " + map.year;
          const timePart = hour + ":" + map.minute + ":" + map.second + " GMT" + sign + hh + mm + " (" + tzLong + ")";
          return { dateStr: datePart, timeStr: timePart, fullStr: datePart + " " + timePart };
        };
        OrigDate.prototype.getTimezoneOffset = function getTimezoneOffset() { return calcOffset(this); };
        OrigDate.prototype.toString = function toString() { return formatStrings(this).fullStr; };
        OrigDate.prototype.toTimeString = function toTimeString() { return formatStrings(this).timeStr; };
        OrigDate.prototype.toDateString = function toDateString() { return formatStrings(this).dateStr; };
        OrigDate.prototype.getFullYear = function getFullYear() { const f = getFakeUtc(this); return f ? f.getUTCFullYear() : NaN; };
        OrigDate.prototype.getMonth = function getMonth() { const f = getFakeUtc(this); return f ? f.getUTCMonth() : NaN; };
        OrigDate.prototype.getDate = function getDate() { const f = getFakeUtc(this); return f ? f.getUTCDate() : NaN; };
        OrigDate.prototype.getDay = function getDay() { const f = getFakeUtc(this); return f ? f.getUTCDay() : NaN; };
        OrigDate.prototype.getHours = function getHours() { const f = getFakeUtc(this); return f ? f.getUTCHours() : NaN; };
        OrigDate.prototype.getMinutes = function getMinutes() { const f = getFakeUtc(this); return f ? f.getUTCMinutes() : NaN; };
        OrigDate.prototype.getSeconds = function getSeconds() { const f = getFakeUtc(this); return f ? f.getUTCSeconds() : NaN; };
        ["toLocaleString", "toLocaleDateString", "toLocaleTimeString"].forEach(function (fnName) {
          const origFn = OrigDate.prototype[fnName];
          if (typeof origFn !== "function") return;
          OrigDate.prototype[fnName] = function (locales, options) {
            const loc = (locales === undefined) ? LOC : locales;
            let opts = options;
            if (opts === undefined) {
              opts = { timeZone: TZ };
            } else if (opts && typeof opts === "object" && opts.timeZone === undefined) {
              opts = OrigObject.create(opts);
              opts.timeZone = TZ;
            }
            return origFn.call(this, loc, opts);
          };
        });
      }
    } catch (_) {}
  }.toString() + ")();\n";

  function applyShieldToRealm(win) {
    if (!win || (typeof win !== "object" && typeof win !== "function")) return;
    try {
      if (patchedRealms.has(win)) return;
      patchedRealms.add(win);
    } catch (_) {
      return;
    }

    const RealmIntl = win.Intl;
    const OrigDateTimeFormat = RealmIntl && RealmIntl.DateTimeFormat;
    const OrigDate = win.Date;
    const RealmObject = win.Object || Object;
    const RealmFunction = win.Function;
    if (!OrigDateTimeFormat || !OrigDate || !RealmFunction) return;

    const US_LANGS = RealmObject.freeze(["en-US", "en"]);

    // 注册伪装函数至当前 Realm 的 native toString 白名单，防止函数签名检测
    const nativeToStringMap = new WeakMap();
    try {
      const origFnToString = RealmFunction.prototype.toString;
      const wrappedFnToString = function toString() {
        if (nativeToStringMap.has(this)) {
          return nativeToStringMap.get(this);
        }
        return origFnToString.call(this);
      };
      nativeToStringMap.set(wrappedFnToString, "function toString() { [native code] }");
      RealmObject.defineProperty(RealmFunction.prototype, "toString", {
        value: wrappedFnToString,
        configurable: true,
        writable: true
      });
    } catch (_) {}

    function markNative(fn, name) {
      try {
        nativeToStringMap.set(fn, "function " + (name || fn.name || "") + "() { [native code] }");
      } catch (_) {}
      return fn;
    }

    // 1. 锁定浏览器首选语言列表为美式英语
    try {
      if (win.Navigator && win.Navigator.prototype) {
        const getLang = markNative(function language() { return TARGET_LOCALE; }, "get language");
        const getLangs = markNative(function languages() { return US_LANGS; }, "get languages");
        RealmObject.defineProperty(win.Navigator.prototype, "language", {
          get: getLang,
          configurable: true
        });
        RealmObject.defineProperty(win.Navigator.prototype, "languages", {
          get: getLangs,
          configurable: true
        });
      }
    } catch (_) {}

    // 2. 锁定 Intl 系统时区为 America/New_York 及默认区域为 en-US
    try {
      const WrappedDTF = function DateTimeFormat(locales, options) {
        const loc = (locales === undefined) ? TARGET_LOCALE : locales;
        let opts = options;
        if (opts === undefined) {
          opts = { timeZone: TARGET_TZ };
        } else if (opts && typeof opts === "object" && opts.timeZone === undefined) {
          opts = RealmObject.create(opts);
          opts.timeZone = TARGET_TZ;
        }
        if (new.target) {
          return Reflect.construct(OrigDateTimeFormat, [loc, opts], new.target);
        }
        return OrigDateTimeFormat(loc, opts);
      };
      WrappedDTF.prototype = OrigDateTimeFormat.prototype;
      RealmObject.setPrototypeOf(WrappedDTF, OrigDateTimeFormat);
      if (typeof OrigDateTimeFormat.supportedLocalesOf === "function") {
        WrappedDTF.supportedLocalesOf = OrigDateTimeFormat.supportedLocalesOf.bind(OrigDateTimeFormat);
      }
      markNative(WrappedDTF, "DateTimeFormat");
      RealmIntl.DateTimeFormat = WrappedDTF;

      ["NumberFormat", "Collator", "PluralRules", "RelativeTimeFormat", "ListFormat"].forEach(function (name) {
        const Orig = RealmIntl[name];
        if (typeof Orig !== "function") return;
        const Wrapped = function (locales, options) {
          const loc = (locales === undefined) ? TARGET_LOCALE : locales;
          if (new.target) {
            return Reflect.construct(Orig, [loc, options], new.target);
          }
          return Orig(loc, options);
        };
        Wrapped.prototype = Orig.prototype;
        RealmObject.setPrototypeOf(Wrapped, Orig);
        if (typeof Orig.supportedLocalesOf === "function") {
          Wrapped.supportedLocalesOf = Orig.supportedLocalesOf.bind(Orig);
        }
        markNative(Wrapped, name);
        RealmIntl[name] = Wrapped;
      });
    } catch (_) {}

    // 3. 动态计算并锁定 Date 时区偏移与本地时间换算为美东时间（自动兼容夏令时与冬令时）
    try {
      const offsetFmt = new OrigDateTimeFormat("en-US", {
        timeZone: TARGET_TZ,
        timeZoneName: "shortOffset"
      });
      const longTzFmt = new OrigDateTimeFormat("en-US", {
        timeZone: TARGET_TZ,
        timeZoneName: "long"
      });
      const partsFmt = new OrigDateTimeFormat("en-US", {
        timeZone: TARGET_TZ,
        weekday: "short",
        year: "numeric",
        month: "short",
        day: "2-digit",
        hour: "2-digit",
        minute: "2-digit",
        second: "2-digit",
        hour12: false
      });

      function getNYOffsetMinutes(dateObj) {
        const ms = OrigDate.prototype.getTime.call(dateObj);
        if (Number.isNaN(ms)) return NaN;
        const parts = offsetFmt.formatToParts(dateObj);
        for (let i = 0; i < parts.length; i++) {
          if (parts[i].type === "timeZoneName") {
            const m = parts[i].value.match(/GMT([+-])(\d+)(?::(\d+))?/);
            if (m) {
              const sign = m[1] === "-" ? 1 : -1;
              const hrs = parseInt(m[2], 10) || 0;
              const mins = parseInt(m[3] || "0", 10) || 0;
              return sign * (hrs * 60 + mins);
            }
          }
        }
        return 300;
      }

      function getFakeUtcDate(dateObj) {
        const off = getNYOffsetMinutes(dateObj);
        if (Number.isNaN(off)) return null;
        return new OrigDate(OrigDate.prototype.getTime.call(dateObj) - off * 60000);
      }

      function formatNYStrings(dateObj) {
        const off = getNYOffsetMinutes(dateObj);
        if (Number.isNaN(off)) return { dateStr: "Invalid Date", timeStr: "Invalid Date", fullStr: "Invalid Date" };
        const map = {};
        partsFmt.formatToParts(dateObj).forEach(function (p) { map[p.type] = p.value; });
        const hour = map.hour === "24" ? "00" : map.hour;
        const sign = off <= 0 ? "+" : "-";
        const abs = Math.abs(off);
        const hh = String(Math.floor(abs / 60)).padStart(2, "0");
        const mm = String(abs % 60).padStart(2, "0");
        let tzLong = "Eastern Standard Time";
        longTzFmt.formatToParts(dateObj).forEach(function (p) {
          if (p.type === "timeZoneName") tzLong = p.value;
        });
        const datePart = map.weekday + " " + map.month + " " + map.day + " " + map.year;
        const timePart = hour + ":" + map.minute + ":" + map.second + " GMT" + sign + hh + mm + " (" + tzLong + ")";
        return {
          dateStr: datePart,
          timeStr: timePart,
          fullStr: datePart + " " + timePart
        };
      }

      OrigDate.prototype.getTimezoneOffset = markNative(function getTimezoneOffset() {
        return getNYOffsetMinutes(this);
      }, "getTimezoneOffset");

      OrigDate.prototype.toString = markNative(function toString() {
        return formatNYStrings(this).fullStr;
      }, "toString");

      OrigDate.prototype.toTimeString = markNative(function toTimeString() {
        return formatNYStrings(this).timeStr;
      }, "toTimeString");

      OrigDate.prototype.toDateString = markNative(function toDateString() {
        return formatNYStrings(this).dateStr;
      }, "toDateString");

      OrigDate.prototype.getFullYear = markNative(function getFullYear() {
        const fake = getFakeUtcDate(this);
        return fake ? fake.getUTCFullYear() : NaN;
      }, "getFullYear");

      OrigDate.prototype.getMonth = markNative(function getMonth() {
        const fake = getFakeUtcDate(this);
        return fake ? fake.getUTCMonth() : NaN;
      }, "getMonth");

      OrigDate.prototype.getDate = markNative(function getDate() {
        const fake = getFakeUtcDate(this);
        return fake ? fake.getUTCDate() : NaN;
      }, "getDate");

      OrigDate.prototype.getDay = markNative(function getDay() {
        const fake = getFakeUtcDate(this);
        return fake ? fake.getUTCDay() : NaN;
      }, "getDay");

      OrigDate.prototype.getHours = markNative(function getHours() {
        const fake = getFakeUtcDate(this);
        return fake ? fake.getUTCHours() : NaN;
      }, "getHours");

      OrigDate.prototype.getMinutes = markNative(function getMinutes() {
        const fake = getFakeUtcDate(this);
        return fake ? fake.getUTCMinutes() : NaN;
      }, "getMinutes");

      OrigDate.prototype.getSeconds = markNative(function getSeconds() {
        const fake = getFakeUtcDate(this);
        return fake ? fake.getUTCSeconds() : NaN;
      }, "getSeconds");

      ["toLocaleString", "toLocaleDateString", "toLocaleTimeString"].forEach(function (fnName) {
        const origFn = OrigDate.prototype[fnName];
        if (typeof origFn !== "function") return;
        OrigDate.prototype[fnName] = markNative(function (locales, options) {
          const loc = (locales === undefined) ? TARGET_LOCALE : locales;
          let opts = options;
          if (opts === undefined) {
            opts = { timeZone: TARGET_TZ };
          } else if (opts && typeof opts === "object" && opts.timeZone === undefined) {
            opts = RealmObject.create(opts);
            opts.timeZone = TARGET_TZ;
          }
          return origFn.call(this, loc, opts);
        }, fnName);
      });
    } catch (_) {}

    // 4. 拦截 Canvas 宽度法与 FontFaceSet 对中文字体的指纹探测（不影响网页正常显示高清中文）
    function patchCanvasFont(proto) {
      if (!proto) return;
      const desc = RealmObject.getOwnPropertyDescriptor(proto, "font");
      if (!desc || !desc.set || !desc.get) return;
      RealmObject.defineProperty(proto, "font", {
        get: markNative(function font() {
          return desc.get.call(this);
        }, "get font"),
        set: markNative(function font(val) {
          return desc.set.call(this, sanitizeFontString(val));
        }, "set font"),
        configurable: true,
        enumerable: true
      });
    }

    try {
      if (typeof win.CanvasRenderingContext2D !== "undefined") {
        patchCanvasFont(win.CanvasRenderingContext2D.prototype);
      }
      if (typeof win.OffscreenCanvasRenderingContext2D !== "undefined") {
        patchCanvasFont(win.OffscreenCanvasRenderingContext2D.prototype);
      }
    } catch (_) {}

    try {
      if (typeof win.FontFaceSet !== "undefined" && win.FontFaceSet.prototype && win.FontFaceSet.prototype.check) {
        const origCheck = win.FontFaceSet.prototype.check;
        win.FontFaceSet.prototype.check = markNative(function check(font) {
          if (typeof font === "string" && CJK_FONT_RE.test(font)) {
            return false;
          }
          return origCheck.apply(this, arguments);
        }, "check");
      }
    } catch (_) {}

    // 5. 隐藏本机中文 TTS 语音合成列表（防止反欺诈脚本通过 speechSynthesis 识别中文区系统）
    try {
      const synth = win.speechSynthesis;
      const synthProto = (win.SpeechSynthesis && win.SpeechSynthesis.prototype) || (synth && RealmObject.getPrototypeOf(synth));
      if (synthProto && typeof synthProto.getVoices === "function") {
        const origGetVoices = synthProto.getVoices;
        synthProto.getVoices = markNative(function getVoices() {
          const list = origGetVoices.apply(this, arguments);
          if (!Array.isArray(list) || list.length === 0) return list;
          const filtered = list.filter(function (v) {
            const lang = (v && v.lang) || "";
            const name = (v && v.name) || "";
            return !CJK_VOICE_LANG_RE.test(lang) && !CJK_VOICE_NAME_RE.test(name);
          });
          return filtered.length > 0 ? filtered : list;
        }, "getVoices");
      }
    } catch (_) {}

    // 6. 拦截 WebRTC STUN/TURN 外部打洞探测，双重杜绝物理宽带 IP 暴露
    function sanitizeRTCConfig(config) {
      if (!config || typeof config !== "object") {
        return { iceServers: [] };
      }
      const copy = RealmObject.assign({}, config);
      copy.iceServers = [];
      return copy;
    }

    function wrapPeerConnection(OrigPC, name) {
      if (!OrigPC) return OrigPC;
      const WrappedPC = function (config, constraints) {
        return new OrigPC(sanitizeRTCConfig(config), constraints);
      };
      WrappedPC.prototype = OrigPC.prototype;
      RealmObject.setPrototypeOf(WrappedPC, OrigPC);
      return markNative(WrappedPC, name);
    }

    try {
      if (typeof win.RTCPeerConnection !== "undefined") {
        win.RTCPeerConnection = wrapPeerConnection(win.RTCPeerConnection, "RTCPeerConnection");
      }
      if (typeof win.webkitRTCPeerConnection !== "undefined") {
        win.webkitRTCPeerConnection = wrapPeerConnection(win.webkitRTCPeerConnection, "webkitRTCPeerConnection");
      }
    } catch (_) {}

    // 7. 守护同源动态空白 iframe（同步对齐美东时区与美式语言，杜绝 about:blank 子窗口穿帮）
    try {
      if (win.HTMLIFrameElement && win.HTMLIFrameElement.prototype) {
        const iframeProto = win.HTMLIFrameElement.prototype;
        const cwDesc = RealmObject.getOwnPropertyDescriptor(iframeProto, "contentWindow");
        if (cwDesc && typeof cwDesc.get === "function") {
          RealmObject.defineProperty(iframeProto, "contentWindow", {
            get: markNative(function contentWindow() {
              const subWin = cwDesc.get.call(this);
              try {
                if (subWin && subWin.Date) {
                  applyShieldToRealm(subWin);
                }
              } catch (_) {}
              return subWin;
            }, "get contentWindow"),
            configurable: true,
            enumerable: true
          });
        }
        const cdDesc = RealmObject.getOwnPropertyDescriptor(iframeProto, "contentDocument");
        if (cdDesc && typeof cdDesc.get === "function") {
          RealmObject.defineProperty(iframeProto, "contentDocument", {
            get: markNative(function contentDocument() {
              const subDoc = cdDesc.get.call(this);
              try {
                if (subDoc && subDoc.defaultView && subDoc.defaultView.Date) {
                  applyShieldToRealm(subDoc.defaultView);
                }
              } catch (_) {}
              return subDoc;
            }, "get contentDocument"),
            configurable: true,
            enumerable: true
          });
        }
      }
    } catch (_) {}

    // 8. 守护内联 Blob Web Worker 后台线程（源头内存合并，避免 importScripts 遇到同步 revokeObjectURL 时报错崩溃）
    try {
      const OrigWorker = win.Worker;
      const OrigBlob = win.Blob;
      const OrigURL = win.URL;
      if (
        typeof OrigWorker === "function" &&
        typeof OrigBlob === "function" &&
        OrigURL &&
        typeof OrigURL.createObjectURL === "function" &&
        typeof OrigURL.revokeObjectURL === "function"
      ) {
        const origCreateObjectURL = OrigURL.createObjectURL;
        const origRevokeObjectURL = OrigURL.revokeObjectURL;
        const blobMap = new Map();
        const MAX_BLOB_CACHE = 256;
        const MAX_BLOB_SIZE = 20 * 1024 * 1024;
        const MEDIA_MIME_RE = /^(image|video|audio)\//i;

        OrigURL.createObjectURL = markNative(function createObjectURL(obj) {
          const url = Reflect.apply(origCreateObjectURL, this, arguments);
          try {
            const isBlobLike = obj && typeof obj === "object" && (obj instanceof OrigBlob || (typeof obj.size === "number" && typeof obj.slice === "function"));
            if (isBlobLike && obj.size < MAX_BLOB_SIZE && !MEDIA_MIME_RE.test(obj.type || "")) {
              if (blobMap.size >= MAX_BLOB_CACHE) {
                const oldestKey = blobMap.keys().next().value;
                if (oldestKey !== undefined) blobMap.delete(oldestKey);
              }
              blobMap.set(url, obj);
            }
          } catch (_) {}
          return url;
        }, "createObjectURL");

        OrigURL.revokeObjectURL = markNative(function revokeObjectURL(url) {
          try {
            blobMap.delete(String(url));
          } catch (_) {}
          return Reflect.apply(origRevokeObjectURL, this, arguments);
        }, "revokeObjectURL");

        const WrappedWorker = function Worker(scriptURL, options) {
          if (!new.target) {
            return OrigWorker.apply(this, arguments);
          }
          const urlStr = (scriptURL && typeof scriptURL === "object" && "href" in scriptURL) ? String(scriptURL.href) : String(scriptURL);
          if (typeof urlStr === "string" && urlStr.indexOf("blob:") === 0 && blobMap.has(urlStr)) {
            const origBlob = blobMap.get(urlStr);
            let mergedUrl = "";
            try {
              const mergedBlob = new OrigBlob(
                [WORKER_BOOTSTRAP_CODE, "\n", origBlob],
                { type: origBlob.type || "application/javascript" }
              );
              mergedUrl = origCreateObjectURL.call(OrigURL, mergedBlob);
              const args = arguments.length > 1 ? [mergedUrl, options] : [mergedUrl];
              return Reflect.construct(OrigWorker, args, new.target);
            } catch (_) {
              // 若合并构造失败，平滑回退原生 Worker，确保页面功能正常
            } finally {
              if (mergedUrl) {
                try { origRevokeObjectURL.call(OrigURL, mergedUrl); } catch (_) {}
              }
            }
          }
          return Reflect.construct(OrigWorker, arguments, new.target);
        };
        WrappedWorker.prototype = OrigWorker.prototype;
        RealmObject.setPrototypeOf(WrappedWorker, OrigWorker);
        win.Worker = markNative(WrappedWorker, "Worker");
      }
    } catch (_) {}
  }

  applyShieldToRealm(window);
})();
