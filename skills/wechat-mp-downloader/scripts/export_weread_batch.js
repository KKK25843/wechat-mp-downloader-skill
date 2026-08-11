/* Run in the console on an authenticated https://weread.qq.com/web/mp/reader/... page. */
(async () => {
  "use strict";

  const PAGE_INTERVAL_MS = 2500;
  const ACCOUNT_INTERVAL_MS = 8000;
  const REQUEST_TIMEOUT_MS = 30000;
  const MAX_PAGES_PER_ACCOUNT = 200;
  const MAX_ACCOUNTS = 20;
  const config = globalThis.__WECHAT_MP_DOWNLOADER_CONFIG__ || {};
  const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

  function describeCode(code) {
    if (code === -2012 || code === -2010) return `${code}，登录已超时，请重新登录并刷新当前阅读器页一次`;
    if (code === -2041) return `${code}，当前不是有效阅读器上下文，请从“我的书架”重新打开公众号`;
    return String(code);
  }

  async function fetchJson(url, options, label) {
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), REQUEST_TIMEOUT_MS);
    try {
      const response = await fetch(url, {
        ...(options || {}),
        credentials: "include",
        cache: "no-store",
        signal: controller.signal
      });
      if (!response.ok) throw new Error(`${label}：HTTP ${response.status}`);
      let payload;
      try {
        payload = await response.json();
      } catch (_) {
        throw new Error(`${label}：响应不是有效 JSON`);
      }
      const code = Number(payload.errCode ?? payload.errcode ?? 0);
      if (code !== 0) throw new Error(`${label}：errCode=${describeCode(code)}，本轮停止且不重试`);
      return payload;
    } catch (error) {
      if (error?.name === "AbortError") {
        throw new Error(`${label}：请求超过 ${REQUEST_TIMEOUT_MS / 1000} 秒，本轮停止且不重试`);
      }
      throw error;
    } finally {
      clearTimeout(timer);
    }
  }

  function captchaVisible() {
    const nodes = document.querySelectorAll('[id*="captcha"], [class*="tcaptcha"], iframe[src*="captcha"]');
    return [...nodes].some((node) => {
      for (let current = node; current; current = current.parentElement) {
        const style = getComputedStyle(current);
        if (style.display === "none" || style.visibility === "hidden" || Number(style.opacity) === 0) {
          return false;
        }
      }
      const rect = node.getBoundingClientRect();
      return rect.width > 0 && rect.height > 0;
    });
  }

  function validDate(value) {
    return /^\d{4}-\d{2}-\d{2}$/.test(value) && !Number.isNaN(Date.parse(`${value}T00:00:00+08:00`));
  }

  function localDate(unixSeconds) {
    const timestamp = Number(unixSeconds || 0);
    if (!Number.isFinite(timestamp) || timestamp <= 0) return "";
    const date = new Date((timestamp > 1e12 ? Math.floor(timestamp / 1000) : timestamp) * 1000);
    const parts = new Intl.DateTimeFormat("en", {
      timeZone: "Asia/Shanghai", year: "numeric", month: "2-digit", day: "2-digit"
    }).formatToParts(date);
    const values = Object.fromEntries(parts.map((part) => [part.type, part.value]));
    return `${values.year}-${values.month}-${values.day}`;
  }

  function originalUrl(originalId) {
    const token = String(originalId || "").trim().replace(/~/g, "_");
    return token ? `https://mp.weixin.qq.com/s/${encodeURIComponent(token)}` : "";
  }

  function downloadJson(payload, filename) {
    const blob = new Blob([JSON.stringify(payload, null, 2)], { type: "application/json;charset=utf-8" });
    const link = document.createElement("a");
    link.href = URL.createObjectURL(blob);
    link.download = filename;
    document.body.appendChild(link);
    link.click();
    link.remove();
    setTimeout(() => URL.revokeObjectURL(link.href), 1000);
  }

  if (location.hostname !== "weread.qq.com" || !location.pathname.startsWith("/web/mp/reader/")) {
    throw new Error("必须在微信读书公众号阅读器页运行，不能在首页运行");
  }
  if (captchaVisible()) throw new Error("检测到验证码，请由用户本人完成后再重新运行");

  const rawSelectors = Array.isArray(config.accounts)
    ? config.accounts.join(",")
    : (prompt("输入公众号准确名称或 Book ID；多个用逗号或换行分隔。", "") || "");
  const selectors = [...new Set(rawSelectors.split(/[，,;；\n]+/).map((s) => s.trim()).filter(Boolean))];
  if (!selectors.length) throw new Error("没有指定公众号；为避免误抓，不支持空值代表全部");
  if (selectors.length > MAX_ACCOUNTS) throw new Error(`一次最多 ${MAX_ACCOUNTS} 个公众号`);

  const startDate = String(config.startDate || prompt("开始日期（YYYY-MM-DD）", "") || "").trim();
  const endDate = String(config.endDate || prompt("结束日期（YYYY-MM-DD）", "") || "").trim();
  if (!validDate(startDate) || !validDate(endDate) || startDate > endDate) {
    throw new Error("日期格式或范围无效");
  }

  const shelf = await fetchJson(
    "/web/shelf/sync?synckey=0&teenmode=0&album=1",
    {},
    "读取书架"
  );
  const available = (shelf.books || [])
    .filter((book) => String(book.bookId || "").startsWith("MP_WXS_"))
    .map((book) => ({ account: String(book.title || "").trim(), bookId: String(book.bookId || "") }));

  const selected = selectors.map((selector) => {
    const exact = available.filter((item) => item.account === selector || item.bookId === selector);
    const matches = exact.length ? exact : available.filter((item) => item.account.includes(selector));
    if (matches.length !== 1) throw new Error(`“${selector}”匹配到 ${matches.length} 个公众号，请使用准确名称或 Book ID`);
    return matches[0];
  }).filter((item, index, all) => all.findIndex((candidate) => candidate.bookId === item.bookId) === index);

  async function exportAccount(account) {
    let offset = 0;
    let completed = false;
    const articles = [];
    const seenArticles = new Set();
    const seenPages = new Set();

    for (let page = 0; page < MAX_PAGES_PER_ACCOUNT; page += 1) {
      if (page > 0) await sleep(PAGE_INTERVAL_MS);
      if (captchaVisible()) throw new Error(`${account.account}：导出中出现验证码`);
      console.log(`[${account.account}] 第 ${page + 1} 页，offset=${offset}`);

      const payload = await fetchJson(
        `/web/mp/articles?bookId=${encodeURIComponent(account.bookId)}&offset=${offset}`,
        {},
        `${account.account} 第 ${page + 1} 页`
      );
      const groups = Array.isArray(payload.reviews) ? payload.reviews : [];
      if (!groups.length) {
        completed = true;
        break;
      }

      const pageIds = [];
      const pageDates = [];
      for (const group of groups) {
        for (const subReview of (group.subReviews || [])) {
          const review = subReview.review || {};
          const info = review.mpInfo || {};
          const reviewId = String(review.reviewId || subReview.reviewId || "");
          const timestamp = Number(info.time || review.createTime || group.createTime || 0);
          const date = localDate(timestamp);
          const url = originalUrl(info.originalId);
          pageIds.push(reviewId || `${timestamp}:${info.title || ""}`);
          if (date) pageDates.push(date);
          const key = reviewId || url;
          if (!key || seenArticles.has(key) || !info.title || !url || !date) continue;
          seenArticles.add(key);
          if (date >= startDate && date <= endDate) {
            articles.push({
              reviewId,
              title: String(info.title),
              url,
              publishedAt: timestamp > 1e12 ? Math.floor(timestamp / 1000) : timestamp,
              publishedDate: date,
              cover: String(info.pic_url || ""),
              digest: String(info.content || review.content || "")
            });
          }
        }
      }

      const fingerprint = pageIds.join("|");
      if (!fingerprint || seenPages.has(fingerprint)) {
        throw new Error(`${account.account}：分页重复或无有效标识，已停止`);
      }
      seenPages.add(fingerprint);
      offset += groups.length;

      if (pageDates.length && pageDates.sort()[0] < startDate) {
        completed = true;
        break;
      }
    }

    if (!completed) throw new Error(`${account.account}：达到 ${MAX_PAGES_PER_ACCOUNT} 页上限，拒绝输出不完整清单`);
    articles.sort((a, b) => (b.publishedAt - a.publishedAt) || a.reviewId.localeCompare(b.reviewId));
    return { ...account, pages: seenPages.size, count: articles.length, articles };
  }

  const accounts = [];
  for (let index = 0; index < selected.length; index += 1) {
    if (index > 0) await sleep(ACCOUNT_INTERVAL_MS);
    document.title = `公众号导出 ${index + 1}/${selected.length}：${selected[index].account}`;
    accounts.push(await exportAccount(selected[index]));
  }

  const manifest = {
    schemaVersion: 2,
    source: "weread-browser",
    exportedAt: new Date().toISOString(),
    timezone: "Asia/Shanghai",
    startDate,
    endDate,
    accountCount: accounts.length,
    articleCount: accounts.reduce((sum, item) => sum + item.articles.length, 0),
    accounts
  };
  downloadJson(manifest, `微信公众号批量清单_${startDate}_${endDate}.json`);
  console.table(accounts.map(({ account, bookId, pages, count }) => ({ account, bookId, pages, count })));
  document.title = `公众号导出完成：${manifest.articleCount}篇`;
  return manifest;
})().catch((error) => {
  document.title = `公众号导出失败：${String(error?.message || error).slice(0, 60)}`;
  console.error("WECHAT_MP_EXPORT_ERROR", error);
  throw error;
});
