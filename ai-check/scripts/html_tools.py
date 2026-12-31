#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Controls for working through the flagged passages in the HTML report: filter, "revised" boxes, progress.

Everything is one style block and one script block; the script builds the controls when the page opens. Without
JavaScript, and in print, the report is the plain complete document. Nothing is loaded from the network. The boxes are
kept in the browser (localStorage) under a key of the checked text, so a report of a revised version starts empty.
"""

from __future__ import annotations

import json
from typing import Any

STYLE = """
    .tools { position: sticky; top: 0; z-index: 2; background: #fff; display: flex; flex-wrap: wrap; align-items: center; gap: 6px 14px; padding: 10px 0; margin-bottom: 4px;
             border-bottom: 1px solid var(--line); font-size: 12.5px; }
    .tools .group { display: flex; flex-wrap: wrap; gap: 6px; }
    .tools button { font: inherit; color: var(--ink); background: #fff; border: 1px solid #CDD3DB; border-radius: 4px; padding: 3px 10px; cursor: pointer; }
    .tools button:hover { background: var(--soft); }
    .tools button[aria-pressed="true"] { background: var(--accent); border-color: var(--accent); color: #fff; }
    .tools .progress { margin-left: auto; font-weight: 600; font-variant-numeric: tabular-nums; }
    .tools .hint { flex-basis: 100%; color: var(--muted); font-size: 12px; }
    .tools button:focus-visible, .revised input:focus-visible { outline: 2px solid var(--accent); outline-offset: 2px; }
    .revised { display: inline-flex; align-items: center; gap: 5px; margin-top: 10px; font-size: 12.5px; cursor: pointer; white-space: nowrap; }
    .revised input { width: 15px; height: 15px; margin: 0; accent-color: var(--accent); }
    table.passages tr { scroll-margin-top: 90px; }
    @media screen {
      table.passages tr.is-hidden { display: none; }
      table.passages tr.is-revised .original-text, table.passages tr.is-revised .why { color: #7D8590; }
      table.passages tr.is-revised td.original { border-left-color: var(--line); }
    }
    @media print { .tools, .revised, .tools-empty { display: none !important; } }
"""

SCRIPT = r"""
(function () {
  "use strict";
  var data = JSON.parse(document.getElementById("ai-check-tools").textContent), text = data.text;
  var table = document.querySelector("#passages table.passages");
  if (!table) { return; }
  var rows = Array.prototype.slice.call(table.tBodies[0].rows), risk = "", both = false;

  function make(tag, cls, content) {
    var node = document.createElement(tag);
    if (cls) { node.className = cls; }
    if (content) { node.textContent = content; }
    return node;
  }
  // a passage is known by its text, so the boxes stay right when the same paper is reported again
  function idOf(row) {
    var value = row.querySelector(".original-text").textContent.replace(/\s+/g, ""), hash = 2166136261;
    for (var i = 0; i < value.length; i += 1) { hash = Math.imul(hash ^ value.charCodeAt(i), 16777619); }
    return (hash >>> 0).toString(36) + value.length.toString(36);
  }
  function load() {
    try { return JSON.parse(window.localStorage.getItem(data.key)) || []; } catch (error) { return []; }
  }
  function save(ids) {
    try { window.localStorage.setItem(data.key, JSON.stringify(ids)); } catch (error) { /* the boxes still work until the page is closed */ }
  }

  var bar = make("div", "tools"), group = make("div", "group"), buttons = [], progress = make("span", "progress");
  var empty = make("p", "lead tools-empty", text.empty);
  bar.setAttribute("role", "group");
  bar.setAttribute("aria-label", text.filter);
  progress.setAttribute("role", "status");

  function button(label, count, press, pressed) {
    var node = make("button", "", label + " " + count);
    node.type = "button";
    node.addEventListener("click", function () { press(); show(); });
    group.appendChild(node);
    buttons.push([node, pressed]);
  }
  function show() {
    var shown = 0;
    rows.forEach(function (row) {
      var visible = (!risk || row.classList.contains(risk)) && (!both || row.getAttribute("data-second") === "both");
      row.classList.toggle("is-hidden", !visible);
      shown += visible ? 1 : 0;
    });
    empty.hidden = shown > 0;
    buttons.forEach(function (item) { item[0].setAttribute("aria-pressed", String(item[1]())); });
  }
  function count(test) { return rows.filter(test).length; }

  button(text.all, rows.length, function () { risk = ""; both = false; }, function () { return !risk && !both; });
  [["high", text.high], ["medium", text.medium], ["low", text.low]].forEach(function (tier) {
    var number = count(function (row) { return row.classList.contains(tier[0]); });
    if (number) {
      button(tier[1], number, function () { risk = risk === tier[0] ? "" : tier[0]; }, function () { return risk === tier[0]; });
    }
  });
  if (data.second) {
    button(text.both, count(function (row) { return row.getAttribute("data-second") === "both"; }), function () { both = !both; }, function () { return both; });
  }

  var boxes = rows.map(function (row) {
    var label = make("label", "revised"), box = make("input");
    box.type = "checkbox";
    box.value = idOf(row);
    box.addEventListener("change", function () {
      // passages of this text that another report of it lists and this one does not keep their mark
      var here = boxes.map(function (item) { return item.value; });
      save(load().filter(function (id) { return here.indexOf(id) < 0; }).concat(marked()));
      paint();
    });
    label.appendChild(box);
    label.appendChild(document.createTextNode(text.revised));
    row.cells[row.cells.length - 1].appendChild(label);
    return box;
  });
  function marked() { return boxes.filter(function (box) { return box.checked; }).map(function (box) { return box.value; }); }
  function paint() {
    boxes.forEach(function (box, index) { rows[index].classList.toggle("is-revised", box.checked); });
    progress.textContent = text.progress.replace("{done}", marked().length).replace("{all}", rows.length);
  }

  // a block of the position strip or a link in a table leads to a passage that the filter hides: show all again
  document.addEventListener("click", function (event) {
    var link = event.target.closest ? event.target.closest('a[href^="#"]') : null;
    var row = link && document.getElementById(decodeURIComponent((link.getAttribute("href") || "").slice(1)));
    if (row && row.classList.contains("is-hidden")) { risk = ""; both = false; show(); }
  });

  bar.appendChild(group);
  bar.appendChild(progress);
  bar.appendChild(make("span", "hint", text.hint));
  table.parentNode.insertBefore(bar, table);
  table.parentNode.insertBefore(empty, table);
  var before = load();
  boxes.forEach(function (box) { box.checked = before.indexOf(box.value) >= 0; });
  show();
  paint();
}());
"""


def style(extra: str = "") -> str:
    return f'\n  <style id="ai-check-tools-style">{extra}{STYLE}  </style>'


def script(key: str, second: bool) -> str:
    """The data and script blocks for the end of the page, in the report language."""
    from report_lang import L, T

    data: dict[str, Any] = {
        "key": f"ai-check:{key}",
        "second": second,
        "text": {
            "filter": L("筛选片段", "Filter the passages"),
            "all": L("全部", "All"),
            "high": T("高风险"),
            "medium": T("中风险"),
            "low": T("低风险"),
            "both": L("两次都标出", "Flagged both times"),
            "empty": L("没有同时符合这些条件的片段。", "No passage matches these filters."),
            "revised": L("已改", "Revised"),
            "progress": L("已改 {done} / {all}", "{done} of {all} revised"),
            "hint": L("“已改”只记在这台电脑的这个浏览器里，不会改变报告里的 AI 率；论文改完后请重新检测。",
                      "“Revised” is kept in this browser on this computer only and does not change the AI rate in the report; check the paper again when you are done."),
        },
    }
    # "<" as \\u003c: nothing in the data can end the script element
    blob = json.dumps(data, ensure_ascii=False).replace("<", "\\u003c")
    return f'\n<script type="application/json" id="ai-check-tools">{blob}</script>\n<script id="ai-check-tools-script">{SCRIPT}</script>'
