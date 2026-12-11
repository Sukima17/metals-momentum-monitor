/* Confirmed account equity only. All accounts use the same requested calendar window. */
const PaperReturns = (() => {
  const money = new Intl.NumberFormat("zh-CN", {minimumFractionDigits: 2, maximumFractionDigits: 2});
  const iso = date => date.toISOString().slice(0, 10);

  function bounds(period, end) {
    if (period === "all") return ["", end];
    if (period === "month") return [end.slice(0, 7) + "-01", end];
    if (period === "year") return [end.slice(0, 4) + "-01-01", end];
    const start = new Date(end + "T00:00:00Z");
    start.setUTCDate(start.getUTCDate() - (Number(period) - 1));
    return [iso(start), end];
  }

  function calculate(history, from, to) {
    const firstIndex = history.findIndex(row => row.date >= from && row.date <= to);
    if (firstIndex < 0) return null;
    const inRange = history.slice(firstIndex).filter(row => row.date <= to);
    const first = inRange[0], last = inRange[inRange.length - 1];
    if (inRange.some(row => !Number.isFinite(row.equity))) return null;
    const previous = history[firstIndex - 1];
    const base = previous ? previous.equity :
      (Number.isFinite(first.daily_pnl) ? first.equity - first.daily_pnl : null);
    if (!Number.isFinite(base) || base <= 0) return null;
    return {first: first.date, last: last.date, base, equity: last.equity,
      pnl: last.equity - base, percent: (last.equity / base - 1) * 100};
  }

  function render(paper) {
    const panel = document.getElementById("paperReturns");
    if (!panel || !paper) return;
    const select = panel.querySelector("select"), [start, end] = panel.querySelectorAll("input");
    const hint = panel.querySelector("[role=status]"), body = panel.querySelector("tbody");
    const accounts = [["1000万择优组合", paper.daily_history || []],
      ...(paper.individual_forced?.accounts || []).map(a => [a.asset || a.symbol, a.history || []])];
    const dates = accounts.flatMap(([, rows]) => rows.map(row => row.date)).sort();
    if (!dates.length) {
      body.replaceChildren();
      hint.textContent = "等待首次确认权益。";
      return;
    }
    const earliest = dates[0], latest = dates[dates.length - 1];
    for (const input of [start, end]) { input.min = earliest; input.max = latest; }

    function draw() {
      const custom = select.value === "custom";
      for (const input of [start, end]) input.parentElement.hidden = !custom;
      if (!custom) {
        const [from, to] = bounds(select.value, latest);
        start.value = from && from > earliest ? from : earliest;
        end.value = to;
      }
      body.replaceChildren();
      if (!start.value || !end.value || start.value > end.value || !start.validity.valid || !end.validity.valid) {
        hint.textContent = "请选择账本范围内的起止日期，开始日期须早于或等于结束日期。";
        return;
      }
      hint.textContent = start.value + " 至 " + end.value + " · 收益按期末权益相对期初权益计算。新加入的账户从首笔盯市起算，各行列出实际日期。";
      for (const [name, history] of accounts) {
        const r = calculate(history, start.value, end.value);
        const row = body.insertRow();
        row.insertCell().textContent = name;
        if (!r) {
          const cell = row.insertCell();
          cell.colSpan = 5;
          cell.textContent = "所选区间无可核算的权益记录";
          continue;
        }
        const values = [r.first === r.last ? r.first : r.first + " 至 " + r.last,
          money.format(r.base), money.format(r.equity), money.format(r.pnl), r.percent.toFixed(2) + "%"];
        for (const [i, value] of values.entries()) {
          const cell = row.insertCell();
          cell.textContent = value;
          if (i >= 3 && r.pnl !== 0) cell.className = r.pnl > 0 ? "positive" : "negative";
        }
      }
    }
    select.onchange = start.onchange = end.onchange = draw;
    draw();
  }
  return {bounds, calculate, render};
})();
if (typeof module !== "undefined") module.exports = PaperReturns;
