/* Run once in the console on an authenticated https://weread.qq.com page. */
(async () => {
  "use strict";

  const CONFIG_KEY = "__WECHAT_MP_DOWNLOADER_CONFIG__";
  const REQUEST_TIMEOUT_MS = 20000;
  const config = globalThis[CONFIG_KEY] || {};
  const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

  if (location.hostname !== "weread.qq.com") {
    throw new Error("请先打开 https://weread.qq.com/");
  }

  function errorMessage(payload, fallback) {
    const code = Number(payload?.errCode ?? payload?.errcode ?? payload?.status ?? 0);
    const message = String(payload?.errmsg || payload?.message || fallback || "未知错误");
    if (code === -2012 || code === -2010) return `${code}：登录已超时，请重新登录并刷新当前页一次`;
    if (code === -2041) return `${code}：页面上下文无效，请从“我的书架”打开公众号阅读器`;
    return code ? `${code}：${message}` : message;
  }

  async function fetchPayload(url, options = {}) {
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), REQUEST_TIMEOUT_MS);
    try {
      const response = await fetch(url, { ...options, credentials: "include", signal: controller.signal });
      const text = await response.text();
      let payload = {};
      try { payload = JSON.parse(text); } catch (_) {}
      return { response, text, payload };
    } catch (error) {
      if (error?.name === "AbortError") {
        throw new Error(`请求超过 ${REQUEST_TIMEOUT_MS / 1000} 秒：${url}`);
      }
      throw error;
    } finally {
      clearTimeout(timer);
    }
  }

  async function readShelf() {
    const result = await fetchPayload("/web/shelf/sync?synckey=0&teenmode=0&album=1");
    if (!result.response.ok) throw new Error(`读取书架失败：HTTP ${result.response.status}`);
    const code = Number(result.payload.errCode ?? result.payload.errcode ?? 0);
    if (code !== 0) throw new Error(`读取书架失败：${errorMessage(result.payload, result.text.slice(0, 180))}`);
    return result.payload;
  }

  function shelfAccounts(shelf) {
    return (shelf.books || [])
      .filter((book) => String(book.bookId || "").startsWith("MP_WXS_"))
      .map((book) => {
        const match = String(book.deepLink || "").match(/[?&]v=([^&]+)/);
        return {
          account: String(book.title || "").trim(),
          bookId: String(book.bookId || ""),
          readerUrl: match ? `https://weread.qq.com/web/mp/reader/${match[1]}` : ""
        };
      });
  }

  const rawIds = Array.isArray(config.bookIds)
    ? config.bookIds.join(",")
    : (prompt(
        "可选：输入已获确认、需要加入书架的 MP_WXS_ Book ID；多个用逗号分隔。只查看现有书架请留空。",
        ""
      ) || "");
  const bookIds = [...new Set(rawIds.split(/[，,;；\s]+/).map((value) => value.trim()).filter(Boolean))];
  if (bookIds.length > 20 || bookIds.some((id) => !/^MP_WXS_\d+$/.test(id))) {
    throw new Error("Book ID 格式无效或数量超过 20");
  }

  let shelf = await readShelf();
  let accounts = shelfAccounts(shelf);
  const existingIds = new Set(accounts.map((item) => item.bookId));
  const missingBeforeAdd = bookIds.filter((id) => !existingIds.has(id));
  let addWarning = "";

  if (missingBeforeAdd.length) {
    try {
      const result = await fetchPayload("/mp/shelf/addToShelf", {
        method: "POST",
        headers: { "Content-Type": "application/json;charset=UTF-8" },
        body: JSON.stringify({ bookIds: missingBeforeAdd })
      });
      const code = Number(result.payload.errCode ?? result.payload.errcode ?? 0);
      const succeeded = result.payload.succ === 1 || code === 0;
      if (!result.response.ok || !succeeded) {
        throw new Error(errorMessage(result.payload, `HTTP ${result.response.status}：${result.text.slice(0, 180)}`));
      }
    } catch (error) {
      addWarning = String(error?.message || error);
      console.warn(`加入书架接口未正常返回，将以书架实际状态为准：${addWarning}`);
    }

    await sleep(1500);
    shelf = await readShelf();
    accounts = shelfAccounts(shelf);
  }

  const finalIds = new Set(accounts.map((item) => item.bookId));
  const missingAfterAdd = bookIds.filter((id) => !finalIds.has(id));
  if (missingAfterAdd.length) {
    const reason = addWarning ? `；接口信息：${addWarning}` : "";
    throw new Error(`加入书架未完成，仍缺少：${missingAfterAdd.join(", ")}${reason}`);
  }
  if (addWarning && !missingAfterAdd.length) {
    console.warn("接口响应异常，但目标公众号已在书架中，按实际书架状态继续。");
  }

  console.table(accounts);
  if (!accounts.length) throw new Error("书架里没有可用公众号");

  const configuredSelector = String(config.open || config.openAccount || "").trim();
  const selector = configuredSelector || (bookIds[0] || prompt(
    "输入任意一个公众号准确名称或 Book ID，用它打开阅读器页。",
    accounts[0].account
  ));
  const exact = accounts.filter((item) => item.account === selector || item.bookId === selector);
  const partial = exact.length ? exact : accounts.filter((item) => item.account.includes(selector || "\0"));
  if (partial.length !== 1 || !partial[0].readerUrl) {
    throw new Error(`无法唯一确定阅读器页，匹配数：${partial.length}`);
  }

  const result = {
    accountCount: accounts.length,
    requestedBookIds: bookIds,
    addedOrExisting: bookIds.filter((id) => finalIds.has(id)),
    opening: partial[0]
  };
  console.log("WECHAT_MP_PREPARED", result);
  location.assign(partial[0].readerUrl);
  return result;
})();
