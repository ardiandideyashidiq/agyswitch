from __future__ import annotations

import threading
import time
import webbrowser

import uvicorn
from fastapi import FastAPI, HTTPException
from fastapi.responses import HTMLResponse
from pydantic import BaseModel

from agyswitch.desktop import is_desktop_installed, read_desktop_auth, restart_desktop
from agyswitch.history import get_switch_history
from agyswitch.keyring import get_system_token
from agyswitch.quota import fetch_all_quotas
from agyswitch.runner import switch_profile
from agyswitch.vault import (
    Profile,
    delete_profile,
    get_active_profile,
    list_profiles,
    rename_profile,
    save_profile,
)

app = FastAPI(title="agyswitch", description="Profile & quota manager for Antigravity CLI & Desktop")


class SwitchRequest(BaseModel):
    sync_desktop: bool = True
    restart_desktop: bool = False


class RenameRequest(BaseModel):
    new_name: str


class ImportRequest(BaseModel):
    name: str
    source: str = "system"  # "system" or "desktop"


DASHBOARD_HTML = """<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>agyswitch</title>
  <link rel="preconnect" href="https://fonts.googleapis.com" />
  <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin />
  <link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600&family=JetBrains+Mono:wght@400;500;600&display=swap" rel="stylesheet" />
  <style>
    :root {
      --bg: #09090B;
      --surface: #111113;
      --surface-hover: #18181B;
      --border: #27272A;
      --border-subtle: #1E1E22;
      --text: #FAFAFA;
      --text-2: #A1A1AA;
      --text-3: #71717A;
      --accent: #10B981;
      --warn: #F59E0B;
      --danger: #EF4444;
      --sans: 'Inter', -apple-system, BlinkMacSystemFont, sans-serif;
      --mono: 'JetBrains Mono', ui-monospace, SFMono-Regular, Menlo, monospace;
    }

    *, *::before, *::after { box-sizing: border-box; }

    html, body {
      margin: 0;
      background: var(--bg);
      color: var(--text);
      font-family: var(--sans);
      font-size: 13px;
      line-height: 1.45;
      -webkit-font-smoothing: antialiased;
    }

    :focus-visible {
      outline: 1px solid var(--text);
      outline-offset: 2px;
    }

    /* Top Header */
    .header {
      position: sticky;
      top: 0;
      z-index: 20;
      height: 52px;
      background: rgba(9, 9, 11, 0.85);
      backdrop-filter: blur(8px);
      border-bottom: 1px solid var(--border);
      display: flex;
      align-items: center;
      justify-content: space-between;
      padding: 0 24px;
      gap: 16px;
    }

    .header-left {
      display: flex;
      align-items: center;
      gap: 16px;
      min-width: 0;
    }

    .wordmark {
      font-family: var(--mono);
      font-size: 14px;
      font-weight: 600;
      letter-spacing: -0.02em;
      color: var(--text);
      display: flex;
      align-items: center;
      gap: 8px;
    }

    .wordmark-dot {
      width: 7px;
      height: 7px;
      border-radius: 50%;
      background: var(--accent);
    }

    .divider-v {
      width: 1px;
      height: 16px;
      background: var(--border);
    }

    .nav-tabs {
      display: flex;
      align-items: center;
      gap: 4px;
    }

    .nav-tab {
      background: none;
      border: none;
      color: var(--text-3);
      font-family: var(--sans);
      font-size: 13px;
      font-weight: 500;
      padding: 5px 10px;
      border-radius: 5px;
      cursor: pointer;
      transition: color 120ms ease, background 120ms ease;
    }

    .nav-tab:hover { color: var(--text-2); }
    .nav-tab[aria-selected="true"] {
      color: var(--text);
      background: var(--surface-hover);
    }

    .header-right {
      display: flex;
      align-items: center;
      gap: 8px;
    }

    /* Buttons */
    .btn {
      display: inline-flex;
      align-items: center;
      gap: 6px;
      height: 28px;
      padding: 0 10px;
      font-family: var(--sans);
      font-size: 12px;
      font-weight: 500;
      color: var(--text-2);
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: 6px;
      cursor: pointer;
      transition: color 120ms ease, background 120ms ease, border-color 120ms ease;
      white-space: nowrap;
    }

    .btn:hover:not(:disabled) {
      color: var(--text);
      background: var(--surface-hover);
      border-color: #3F3F46;
    }

    .btn:disabled { opacity: 0.45; cursor: not-allowed; }

    .btn-solid {
      background: var(--text);
      color: var(--bg);
      border-color: var(--text);
      font-weight: 600;
    }

    .btn-solid:hover:not(:disabled) {
      background: #E4E4E7;
      border-color: #E4E4E7;
      color: var(--bg);
    }

    .btn-ghost {
      background: transparent;
      border-color: transparent;
    }

    .btn-ghost:hover:not(:disabled) {
      background: var(--surface-hover);
      border-color: transparent;
    }

    .btn-danger:hover:not(:disabled) {
      color: #FCA5A5;
      border-color: rgba(239, 68, 68, 0.45);
      background: rgba(239, 68, 68, 0.1);
    }

    .icon { width: 13px; height: 13px; flex-shrink: 0; }
    .spin { animation: spin 0.8s linear infinite; }
    @keyframes spin { to { transform: rotate(360deg); } }

    /* Main Container */
    .main {
      max-width: 1120px;
      margin: 0 auto;
      padding: 20px 24px 64px;
    }

    /* Subbar */
    .subbar {
      display: flex;
      flex-wrap: wrap;
      align-items: center;
      justify-content: space-between;
      gap: 12px;
      margin-bottom: 14px;
    }

    .meta-strip {
      display: flex;
      align-items: center;
      gap: 14px;
      font-size: 12px;
      color: var(--text-3);
      font-family: var(--mono);
    }

    .meta-strip strong { color: var(--text-2); font-weight: 500; }
    .meta-strip .ok { color: var(--accent); }

    .search-box {
      position: relative;
      width: 240px;
    }

    .search-box input {
      width: 100%;
      height: 28px;
      padding: 0 28px 0 10px;
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: 6px;
      color: var(--text);
      font-family: var(--sans);
      font-size: 12px;
    }

    .search-box input::placeholder { color: var(--text-3); }
    .search-box input:focus { border-color: #52525B; outline: none; }

    .kbd {
      position: absolute;
      right: 7px;
      top: 50%;
      transform: translateY(-50%);
      font-family: var(--mono);
      font-size: 10px;
      color: var(--text-3);
      border: 1px solid var(--border);
      border-radius: 3px;
      padding: 0 4px;
      pointer-events: none;
    }

    /* Profile List Table */
    .list-frame {
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: 8px;
      overflow: hidden;
    }

    .list-head, .prof-row {
      display: grid;
      grid-template-columns: minmax(210px, 1.5fr) repeat(4, minmax(115px, 1fr)) 190px;
      align-items: center;
      gap: 12px;
      padding: 0 16px;
    }

    .list-head {
      height: 34px;
      border-bottom: 1px solid var(--border);
      font-size: 11px;
      font-weight: 500;
      text-transform: uppercase;
      letter-spacing: 0.04em;
      color: var(--text-3);
      background: rgba(24, 24, 27, 0.5);
    }

    .prof-group {
      border-bottom: 1px solid var(--border-subtle);
    }

    .prof-group:last-child { border-bottom: none; }

    .prof-row {
      min-height: 54px;
      padding-top: 8px;
      padding-bottom: 8px;
      transition: background 120ms ease;
    }

    .prof-row:hover { background: var(--surface-hover); }

    .prof-row.is-active {
      background: rgba(16, 185, 129, 0.04);
      box-shadow: inset 2px 0 0 var(--accent);
    }

    .ident {
      display: flex;
      align-items: center;
      gap: 10px;
      min-width: 0;
      cursor: pointer;
    }

    .chevron {
      color: var(--text-3);
      transition: transform 140ms ease;
      flex-shrink: 0;
    }

    .prof-group.open .chevron { transform: rotate(90deg); color: var(--text-2); }

    .ident-text { min-width: 0; }

    .ident-top {
      display: flex;
      align-items: center;
      gap: 6px;
    }

    .prof-name {
      font-family: var(--mono);
      font-size: 13px;
      font-weight: 600;
      color: var(--text);
      overflow: hidden;
      text-overflow: ellipsis;
      white-space: nowrap;
    }

    .tier-tag {
      font-family: var(--mono);
      font-size: 10px;
      font-weight: 500;
      color: var(--text-3);
      border: 1px solid var(--border);
      border-radius: 4px;
      padding: 0 4px;
      line-height: 16px;
    }

    .active-tag {
      font-family: var(--mono);
      font-size: 10px;
      font-weight: 500;
      color: var(--accent);
      background: rgba(16, 185, 129, 0.12);
      border-radius: 4px;
      padding: 0 5px;
      line-height: 16px;
    }

    .prof-email {
      font-size: 11.5px;
      color: var(--text-3);
      overflow: hidden;
      text-overflow: ellipsis;
      white-space: nowrap;
    }

    /* Quota Cell */
    .q-cell {
      display: flex;
      flex-direction: column;
      gap: 4px;
    }

    .q-top {
      display: flex;
      justify-content: space-between;
      align-items: baseline;
      font-family: var(--mono);
      font-size: 11.5px;
    }

    .q-pct { color: var(--text); font-weight: 500; }
    .q-rst { color: var(--text-3); font-size: 10.5px; }

    .q-track {
      height: 4px;
      background: #27272A;
      border-radius: 2px;
      overflow: hidden;
    }

    .q-fill {
      height: 100%;
      border-radius: 2px;
      transition: width 260ms ease;
    }

    .fill-hi { background: var(--accent); }
    .fill-md { background: var(--warn); }
    .fill-lo { background: var(--danger); }

    .err-cell {
      grid-column: span 4;
      font-family: var(--mono);
      font-size: 11.5px;
      color: #FCA5A5;
      overflow: hidden;
      text-overflow: ellipsis;
      white-space: nowrap;
    }

    .row-actions {
      display: flex;
      align-items: center;
      justify-content: flex-end;
      gap: 4px;
    }

    /* Expanded Model Drawer */
    .drawer {
      display: none;
      background: #0C0C0E;
      border-top: 1px solid var(--border-subtle);
      padding: 10px 16px 12px 39px;
    }

    .prof-group.open .drawer { display: block; }

    .drawer-grid {
      display: grid;
      grid-template-columns: repeat(auto-fill, minmax(260px, 1fr));
      gap: 8px 20px;
    }

    .model-line {
      display: flex;
      justify-content: space-between;
      align-items: center;
      gap: 10px;
      padding: 4px 0;
      border-bottom: 1px solid #18181B;
      font-size: 12px;
    }

    .model-line-name {
      color: var(--text-2);
      overflow: hidden;
      text-overflow: ellipsis;
      white-space: nowrap;
    }

    .model-line-val {
      font-family: var(--mono);
      font-size: 11.5px;
      color: var(--text);
      white-space: nowrap;
    }

    .model-line-val span { color: var(--text-3); }

    /* History Table */
    .hist-table {
      width: 100%;
      border-collapse: collapse;
    }

    .hist-table th, .hist-table td {
      text-align: left;
      padding: 9px 16px;
      border-bottom: 1px solid var(--border-subtle);
      font-size: 12.5px;
    }

    .hist-table th {
      font-size: 11px;
      font-weight: 500;
      text-transform: uppercase;
      letter-spacing: 0.04em;
      color: var(--text-3);
      background: rgba(24, 24, 27, 0.5);
      border-bottom: 1px solid var(--border);
    }

    .hist-table tr:last-child td { border-bottom: none; }
    .mono { font-family: var(--mono); }

    .empty {
      padding: 48px 24px;
      text-align: center;
      color: var(--text-3);
      font-size: 13px;
    }

    .empty code {
      font-family: var(--mono);
      color: var(--text-2);
      background: var(--surface-hover);
      padding: 2px 5px;
      border-radius: 4px;
    }

    /* Dialogs */
    dialog {
      background: var(--surface);
      color: var(--text);
      border: 1px solid var(--border);
      border-radius: 10px;
      padding: 18px 20px;
      width: min(380px, calc(100vw - 32px));
      box-shadow: 0 20px 50px rgba(0, 0, 0, 0.7);
      overflow: visible;
    }

    dialog::backdrop { background: rgba(0, 0, 0, 0.65); }

    .dlg-title {
      margin: 0 0 4px;
      font-size: 14px;
      font-weight: 600;
    }

    .dlg-sub {
      margin: 0 0 14px;
      font-size: 12px;
      color: var(--text-3);
    }

    .field { margin-bottom: 12px; }
    .field label {
      display: block;
      font-size: 11.5px;
      font-weight: 500;
      color: var(--text-2);
      margin-bottom: 5px;
    }

    .field input, .field select {
      width: 100%;
      height: 32px;
      padding: 0 10px;
      background: var(--bg);
      border: 1px solid var(--border);
      border-radius: 6px;
      color: var(--text);
      font-family: var(--sans);
      font-size: 12.5px;
      color-scheme: dark;
      transition: border-color 120ms ease, background 120ms ease;
    }

    .field input:hover, .field select:hover {
      border-color: #3F3F46;
    }

    .field input:focus, .field select:focus {
      border-color: #52525B;
      outline: none;
    }

    /* Custom Select Menu */
    .cselect {
      position: relative;
      width: 100%;
    }

    .cselect-trigger {
      width: 100%;
      height: 34px;
      padding: 0 10px;
      background: var(--bg);
      border: 1px solid var(--border);
      border-radius: 6px;
      color: var(--text);
      font-family: var(--sans);
      font-size: 12.5px;
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 8px;
      cursor: pointer;
      transition: border-color 120ms ease, background 120ms ease;
    }

    .cselect-trigger:hover { border-color: #3F3F46; background: #0E0E11; }
    .cselect.open .cselect-trigger { border-color: #52525B; }

    .cselect-chev {
      width: 13px;
      height: 13px;
      color: var(--text-3);
      transition: transform 140ms ease;
      flex-shrink: 0;
    }

    .cselect.open .cselect-chev { transform: rotate(180deg); color: var(--text-2); }

    .cselect-menu {
      display: none;
      position: absolute;
      top: calc(100% + 6px);
      left: 0;
      right: 0;
      background: #141417;
      border: 1px solid #3F3F46;
      border-radius: 8px;
      padding: 6px;
      box-shadow: 0 12px 32px rgba(0, 0, 0, 0.65);
      z-index: 40;
      flex-direction: column;
      gap: 4px;
    }

    .cselect.open .cselect-menu { display: flex; }

    .cselect-opt {
      width: 100%;
      background: transparent;
      border: none;
      border-radius: 5px;
      padding: 8px 10px;
      color: var(--text-2);
      font-family: var(--sans);
      font-size: 12.5px;
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 8px;
      cursor: pointer;
      text-align: left;
      transition: background 100ms ease, color 100ms ease;
    }

    .cselect-opt:hover { background: var(--surface-hover); color: var(--text); }
    .cselect-opt[aria-selected="true"] { color: var(--text); background: rgba(255, 255, 255, 0.04); }

    .cselect-opt-sub {
      display: block;
      font-size: 11px;
      color: var(--text-3);
      font-family: var(--mono);
    }

    .cselect-check {
      width: 13px;
      height: 13px;
      color: var(--accent);
      opacity: 0;
      flex-shrink: 0;
    }

    .cselect-opt[aria-selected="true"] .cselect-check { opacity: 1; }

    .dlg-foot {
      display: flex;
      justify-content: flex-end;
      gap: 6px;
      margin-top: 16px;
    }

    /* Toast */
    .toast {
      position: fixed;
      bottom: 18px;
      right: 18px;
      background: var(--surface-hover);
      border: 1px solid var(--border);
      color: var(--text);
      padding: 8px 12px;
      border-radius: 6px;
      font-size: 12px;
      opacity: 0;
      transform: translateY(6px);
      pointer-events: none;
      transition: opacity 160ms ease, transform 160ms ease;
      z-index: 100;
    }

    .toast.show { opacity: 1; transform: translateY(0); }
    .toast.err { border-color: rgba(239, 68, 68, 0.5); color: #FCA5A5; }
    .hidden { display: none !important; }

    @media (max-width: 900px) {
      .list-head { display: none; }
      .prof-row {
        grid-template-columns: 1fr 1fr;
        gap: 10px;
      }
      .ident { grid-column: 1 / -1; }
      .row-actions { grid-column: 1 / -1; justify-content: flex-start; }
      .err-cell { grid-column: 1 / -1; }
    }

    @media (prefers-reduced-motion: reduce) {
      *, *::before, *::after { animation-duration: 0.01ms !important; transition-duration: 0.01ms !important; }
    }
  </style>
</head>
<body>
  <header class="header">
    <div class="header-left">
      <nav class="nav-tabs" role="tablist" aria-label="Views">
        <button class="nav-tab" role="tab" id="tab-profiles" aria-selected="true" onclick="switchTab('profiles')">Profiles</button>
        <button class="nav-tab" role="tab" id="tab-history" aria-selected="false" onclick="switchTab('history')">History</button>
      </nav>
    </div>

    <div class="header-right">
      <button class="btn" onclick="openImportModal()">Import</button>
      <button class="btn" onclick="restartDesktop()" title="Restart Antigravity Desktop IDE">Restart Desktop</button>
      <button class="btn" onclick="loadQuotas(true)" title="Force refresh OAuth tokens and tier metadata">Force Sync</button>
      <button class="btn btn-solid" id="btn-refresh" onclick="loadQuotas(false)">
        <svg class="icon" id="icon-refresh" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round">
          <path d="M21 12a9 9 0 1 1-9-9c2.52 0 4.93 1 6.74 2.74L21 8"/><path d="M21 3v5h-5"/>
        </svg>
        <span>Refresh</span>
      </button>
    </div>
  </header>

  <main class="main">
    <div class="subbar">
      <div class="meta-strip" id="meta-strip">Loading...</div>
      <div class="search-box" id="search-box">
        <input type="search" id="search-input" placeholder="Filter profiles..." aria-label="Filter profiles" oninput="renderList()" />
        <span class="kbd">/</span>
      </div>
    </div>

    <section id="panel-profiles" class="list-frame">
      <div class="list-head">
        <div>Profile</div>
        <div>Gemini 5h</div>
        <div>Gemini Weekly</div>
        <div>Claude / GPT 5h</div>
        <div>Claude / GPT Wk</div>
        <div style="text-align:right">Actions</div>
      </div>
      <div id="profiles-body"></div>
    </section>

    <section id="panel-history" class="list-frame hidden">
      <div id="history-body"></div>
    </section>
  </main>

  <dialog id="modal-import">
    <form method="dialog" onsubmit="submitImport(event)">
      <h2 class="dlg-title">Import Profile</h2>
      <p class="dlg-sub">Pull credentials from Antigravity CLI or Desktop IDE.</p>
      <div class="field">
        <label id="import-source-label">Source</label>
        <input type="hidden" id="import-source" value="system" />
        <div class="cselect" id="cselect-source">
          <button type="button" class="cselect-trigger" aria-haspopup="listbox" aria-expanded="false" aria-labelledby="import-source-label cselect-source-text" onclick="toggleSourceMenu(event)">
            <span id="cselect-source-text">Antigravity CLI (System Keyring)</span>
            <svg class="cselect-chev" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
              <polyline points="6 9 12 15 18 9"/>
            </svg>
          </button>
          <div class="cselect-menu" role="listbox">
            <button type="button" class="cselect-opt" role="option" data-value="system" aria-selected="true" onclick="pickSource('system', 'Antigravity CLI (System Keyring)')">
              <div>
                <div>Antigravity CLI</div>
                <span class="cselect-opt-sub">System Keyring / oauth-token</span>
              </div>
              <svg class="cselect-check" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
                <polyline points="20 6 9 17 4 12"/>
              </svg>
            </button>
            <button type="button" class="cselect-opt" role="option" data-value="desktop" aria-selected="false" onclick="pickSource('desktop', 'Antigravity Desktop (state.vscdb)')">
              <div>
                <div>Antigravity Desktop IDE</div>
                <span class="cselect-opt-sub">state.vscdb</span>
              </div>
              <svg class="cselect-check" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
                <polyline points="20 6 9 17 4 12"/>
              </svg>
            </button>
          </div>
        </div>
      </div>
      <div class="field">
        <label for="import-name">Profile Name</label>
        <input id="import-name" type="text" required placeholder="e.g. work" autocomplete="off" />
      </div>
      <div class="dlg-foot">
        <button type="button" class="btn" onclick="this.closest('dialog').close()">Cancel</button>
        <button type="submit" class="btn btn-solid">Import</button>
      </div>
    </form>
  </dialog>

  <dialog id="modal-rename">
    <form method="dialog" onsubmit="submitRename(event)">
      <h2 class="dlg-title">Rename Profile</h2>
      <p class="dlg-sub">Rename <span class="mono" id="rename-old-label"></span></p>
      <input type="hidden" id="rename-old-name" />
      <div class="field">
        <label for="rename-new-name">New Name</label>
        <input id="rename-new-name" type="text" required autocomplete="off" />
      </div>
      <div class="dlg-foot">
        <button type="button" class="btn" onclick="this.closest('dialog').close()">Cancel</button>
        <button type="submit" class="btn btn-solid">Save</button>
      </div>
    </form>
  </dialog>

  <dialog id="modal-delete">
    <form method="dialog" onsubmit="submitDelete(event)">
      <h2 class="dlg-title">Delete Profile</h2>
      <p class="dlg-sub">Remove <span class="mono" id="delete-name-label"></span> from SQLite? This cannot be undone.</p>
      <input type="hidden" id="delete-target-name" />
      <div class="dlg-foot">
        <button type="button" class="btn" onclick="this.closest('dialog').close()">Cancel</button>
        <button type="submit" class="btn btn-danger">Delete</button>
      </div>
    </form>
  </dialog>

  <div class="toast" id="toast" role="status" aria-live="polite"></div>

  <script>
    let allQuotas = [];
    let activeProfile = null;
    let desktopInstalled = false;
    const expanded = new Set();

    function esc(s) {
      return String(s ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
    }

    function toast(msg, err = false) {
      const el = document.getElementById('toast');
      el.textContent = msg;
      el.classList.toggle('err', err);
      el.classList.add('show');
      clearTimeout(window._t);
      window._t = setTimeout(() => el.classList.remove('show'), 2800);
    }

    function switchTab(tab) {
      const p = tab === 'profiles';
      document.getElementById('tab-profiles').setAttribute('aria-selected', String(p));
      document.getElementById('tab-history').setAttribute('aria-selected', String(!p));
      document.getElementById('panel-profiles').classList.toggle('hidden', !p);
      document.getElementById('panel-history').classList.toggle('hidden', p);
      document.getElementById('search-box').classList.toggle('hidden', !p);
      if (!p) loadHistory();
    }

    function toggleDrawer(name) {
      if (expanded.has(name)) expanded.delete(name);
      else expanded.add(name);
      renderList();
    }

    function fillCls(pct) {
      if (pct > 40) return 'fill-hi';
      if (pct > 15) return 'fill-md';
      return 'fill-lo';
    }

    function qCell(pct, rst) {
      if (pct === null || pct === undefined) {
        return `<div class="q-cell"><div class="q-top"><span class="q-rst">—</span></div></div>`;
      }
      const v = Math.max(0, Math.min(100, Number(pct)));
      return `
        <div class="q-cell">
          <div class="q-top">
            <span class="q-pct">${v.toFixed(1)}%</span>
            <span class="q-rst">${rst && rst !== '-' ? esc(rst) : ''}</span>
          </div>
          <div class="q-track"><div class="q-fill ${fillCls(v)}" style="width:${v}%"></div></div>
        </div>`;
    }

    function renderMeta(profCount) {
      document.getElementById('meta-strip').innerHTML = `
        <span><strong>${profCount}</strong> profiles</span>
        <span>active <strong class="ok">${esc(activeProfile || 'none')}</strong></span>
        <span>desktop <strong class="${desktopInstalled ? 'ok' : ''}">${desktopInstalled ? 'synced' : 'not found'}</strong></span>`;
    }

    function renderList() {
      const body = document.getElementById('profiles-body');
      const q = (document.getElementById('search-input').value || '').trim().toLowerCase();
      const rows = allQuotas.filter(r =>
        !q || (r.profile || '').toLowerCase().includes(q) || (r.email || '').toLowerCase().includes(q)
      );

      if (!rows.length) {
        body.innerHTML = allQuotas.length
          ? `<div class="empty">No profiles matching <code>${esc(q)}</code></div>`
          : `<div class="empty">No profiles yet. Run <code>ags login &lt;name&gt;</code> or click <strong>Import</strong>.</div>`;
        return;
      }

      body.innerHTML = rows.map(item => {
        const name = item.profile;
        const safe = esc(name);
        const isActive = name === activeProfile;
        const isOpen = expanded.has(name);
        const models = item.models || [];
        const gem = models.filter(m => m.is_gemini);
        const tp = models.filter(m => !m.is_gemini);

        const g5 = gem.length ? Math.min(...gem.map(m => m.five_hour_percentage ?? m.percentage)) : null;
        const g5r = gem.length ? (gem[0].five_hour_reset_str || gem[0].reset_str) : '-';
        const gwL = gem.map(m => m.weekly_percentage).filter(v => v != null);
        const gw = gwL.length ? Math.min(...gwL) : null;
        const gwr = gem.length ? gem[0].weekly_reset_str : '-';

        const c5 = tp.length ? Math.min(...tp.map(m => m.five_hour_percentage ?? m.percentage)) : null;
        const c5r = tp.length ? (tp[0].five_hour_reset_str || tp[0].reset_str) : '-';
        const cwL = tp.map(m => m.weekly_percentage).filter(v => v != null);
        const cw = cwL.length ? Math.min(...cwL) : null;
        const cwr = tp.length ? tp[0].weekly_reset_str : '-';

        const cells = item.error
          ? `<div class="err-cell" title="${esc(item.error)}">${esc(item.error)}</div>`
          : `${qCell(g5, g5r)}${qCell(gw, gwr)}${qCell(c5, c5r)}${qCell(cw, cwr)}`;

        const drawer = models.length
          ? `<div class="drawer">
              <div class="drawer-grid">
                ${models.map(m => `
                  <div class="model-line">
                    <span class="model-line-name">${esc(m.name)}</span>
                    <span class="model-line-val">${Number(m.five_hour_percentage ?? m.percentage).toFixed(1)}% <span>${m.weekly_percentage != null ? '/ ' + Number(m.weekly_percentage).toFixed(1) + '% wk' : ''}</span></span>
                  </div>`).join('')}
              </div>
            </div>`
          : '';

        return `
          <div class="prof-group ${isOpen ? 'open' : ''}">
            <div class="prof-row ${isActive ? 'is-active' : ''}">
              <div class="ident" onclick="toggleDrawer('${safe}')" title="Click to toggle model breakdown">
                <svg class="icon chevron" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
                  <polyline points="9 18 15 12 9 6"/>
                </svg>
                <div class="ident-text">
                  <div class="ident-top">
                    <span class="prof-name">${safe}</span>
                    ${item.tier ? `<span class="tier-tag">${esc(item.tier)}</span>` : ''}
                    ${isActive ? `<span class="active-tag">active</span>` : ''}
                  </div>
                  <div class="prof-email">${esc(item.email || '—')}</div>
                </div>
              </div>
              ${cells}
              <div class="row-actions">
                <button class="btn ${isActive ? '' : 'btn-solid'}" onclick="doSwitch('${safe}', false)">Use</button>
                <button class="btn" onclick="doSwitch('${safe}', true)" title="Switch and restart Antigravity Desktop">+IDE</button>
                <button class="btn btn-ghost" onclick="openRenameModal('${safe}')" title="Rename" aria-label="Rename ${safe}">
                  <svg class="icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
                    <path d="M17 3a2.85 2.83 0 1 1 4 4L7.5 20.5 2 22l1.5-5.5Z"/>
                  </svg>
                </button>
                <button class="btn btn-ghost btn-danger" onclick="openDeleteModal('${safe}')" title="Delete" aria-label="Delete ${safe}">
                  <svg class="icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
                    <path d="M3 6h18"/><path d="M19 6v14c0 1-1 2-2 2H7c-1 0-2-1-2-2V6"/><path d="M8 6V4c0-1 1-2 2-2h4c1 0 2 1 2 2v2"/>
                  </svg>
                </button>
              </div>
            </div>
            ${drawer}
          </div>`;
      }).join('');
    }

    async function loadQuotas(force) {
      const btn = document.getElementById('btn-refresh');
      const icon = document.getElementById('icon-refresh');
      btn.disabled = true;
      icon.classList.add('spin');
      try {
        const [pRes, qRes] = await Promise.all([
          fetch('/api/profiles'),
          fetch(`/api/quotas?force_refresh=${force ? 'true' : 'false'}`)
        ]);
        const pData = await pRes.json();
        const qData = await qRes.json();
        activeProfile = pData.active_profile;
        desktopInstalled = pData.desktop_installed;
        allQuotas = qData.quotas || [];
        renderMeta(pData.profiles.length);
        renderList();
      } catch (e) {
        toast('Failed to fetch quotas: ' + e, true);
      } finally {
        btn.disabled = false;
        icon.classList.remove('spin');
      }
    }

    async function loadHistory() {
      const res = await fetch('/api/history');
      const data = await res.json();
      const rows = data.history || [];
      const el = document.getElementById('history-body');
      if (!rows.length) {
        el.innerHTML = `<div class="empty">No switch history recorded yet.</div>`;
        return;
      }
      el.innerHTML = `<table class="hist-table">
        <thead><tr><th>Timestamp</th><th>Profile</th><th>Email</th><th>Source</th></tr></thead>
        <tbody>${rows.slice(0, 40).map(r => `
          <tr>
            <td class="mono" style="color:var(--text-3)">${esc(new Date(r.timestamp).toLocaleString())}</td>
            <td class="mono"><strong>${esc(r.profile)}</strong></td>
            <td style="color:var(--text-2)">${esc(r.email || '—')}</td>
            <td><span class="tier-tag">${esc(r.source || 'manual')}</span></td>
          </tr>`).join('')}
        </tbody>
      </table>`;
    }

    async function doSwitch(name, restart) {
      const res = await fetch(`/api/profiles/${encodeURIComponent(name)}/switch`, {
        method: 'POST',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({sync_desktop: true, restart_desktop: restart})
      });
      const data = await res.json();
      if (!res.ok) return toast(data.detail || 'Switch failed', true);
      toast(`Switched to ${name}` + (restart ? ' + restarted Desktop' : ''));
      await loadQuotas(false);
    }

    function openImportModal() {
      document.getElementById('import-name').value = '';
      pickSource('system', 'Antigravity CLI (System Keyring)');
      document.getElementById('cselect-source').classList.remove('open');
      document.getElementById('modal-import').showModal();
    }

    function toggleSourceMenu(e) {
      e.stopPropagation();
      const wrap = document.getElementById('cselect-source');
      const isOpen = wrap.classList.toggle('open');
      wrap.querySelector('.cselect-trigger').setAttribute('aria-expanded', String(isOpen));
    }

    function pickSource(val, label) {
      document.getElementById('import-source').value = val;
      document.getElementById('cselect-source-text').textContent = label;
      const wrap = document.getElementById('cselect-source');
      wrap.querySelectorAll('.cselect-opt').forEach(opt => {
        opt.setAttribute('aria-selected', String(opt.dataset.value === val));
      });
      wrap.classList.remove('open');
      wrap.querySelector('.cselect-trigger').setAttribute('aria-expanded', 'false');
    }

    document.addEventListener('click', () => {
      const wrap = document.getElementById('cselect-source');
      if (wrap) {
        wrap.classList.remove('open');
        wrap.querySelector('.cselect-trigger').setAttribute('aria-expanded', 'false');
      }
    });

    async function submitImport(e) {
      e.preventDefault();
      const name = document.getElementById('import-name').value.trim();
      const source = document.getElementById('import-source').value;
      document.getElementById('modal-import').close();
      if (!name) return;
      const res = await fetch('/api/import', {
        method: 'POST',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({name, source})
      });
      const data = await res.json();
      if (!res.ok) return toast(data.detail || 'Import failed', true);
      toast(`Imported ${name}`);
      await loadQuotas(false);
    }

    function openRenameModal(oldName) {
      document.getElementById('rename-old-name').value = oldName;
      document.getElementById('rename-old-label').textContent = oldName;
      document.getElementById('rename-new-name').value = oldName;
      document.getElementById('modal-rename').showModal();
    }

    async function submitRename(e) {
      e.preventDefault();
      const oldName = document.getElementById('rename-old-name').value;
      const newName = document.getElementById('rename-new-name').value.trim();
      document.getElementById('modal-rename').close();
      if (!newName || newName === oldName) return;
      const res = await fetch(`/api/profiles/${encodeURIComponent(oldName)}/rename`, {
        method: 'POST',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({new_name: newName})
      });
      const data = await res.json();
      if (!res.ok) return toast(data.detail || 'Rename failed', true);
      toast(`Renamed ${oldName} -> ${newName}`);
      await loadQuotas(false);
    }

    function openDeleteModal(name) {
      document.getElementById('delete-target-name').value = name;
      document.getElementById('delete-name-label').textContent = name;
      document.getElementById('modal-delete').showModal();
    }

    async function submitDelete(e) {
      e.preventDefault();
      const name = document.getElementById('delete-target-name').value;
      document.getElementById('modal-delete').close();
      const res = await fetch(`/api/profiles/${encodeURIComponent(name)}`, {method: 'DELETE'});
      const data = await res.json();
      if (!res.ok) return toast(data.detail || 'Delete failed', true);
      toast(`Deleted ${name}`);
      await loadQuotas(false);
    }

    async function restartDesktop() {
      const res = await fetch('/api/desktop/restart', {method: 'POST'});
      const data = await res.json();
      toast(data.ok ? 'Restarted Antigravity Desktop' : 'Desktop executable not found', !data.ok);
    }

    document.addEventListener('keydown', e => {
      if (e.key === '/' && document.activeElement.tagName !== 'INPUT') {
        e.preventDefault();
        document.getElementById('search-input').focus();
      }
    });

    loadQuotas(false);
  </script>
</body>
</html>
"""


@app.get("/", response_class=HTMLResponse)
def index() -> str:
    return DASHBOARD_HTML


@app.get("/api/profiles")
def api_list_profiles() -> dict:
    profiles = list_profiles()
    return {
        "active_profile": get_active_profile(),
        "desktop_installed": is_desktop_installed(),
        "profiles": [
            {
                "name": p.name,
                "email": p.email,
                "expiry": p.expiry,
                "created_at": p.created_at,
                "updated_at": p.updated_at,
            }
            for p in profiles
        ],
    }


@app.get("/api/quotas")
def api_quotas(force_refresh: bool = False) -> dict:
    profiles = list_profiles()
    quotas = fetch_all_quotas(
        profiles,
        force_refresh_token=force_refresh,
        force_refresh_tier=force_refresh,
    )
    quotas.sort(
        key=lambda r: (
            0 if r.get("error") else 1,
            r.get("min_gemini_quota", 0.0),
            r.get("avg_gemini_quota", 0.0),
        ),
        reverse=True,
    )
    return {"active_profile": get_active_profile(), "quotas": quotas}


@app.post("/api/profiles/{name}/switch")
def api_switch_profile(name: str, req: SwitchRequest) -> dict:
    try:
        profile = switch_profile(
            name,
            verbose=False,
            sync_desktop=req.sync_desktop,
            restart_desktop_app=req.restart_desktop,
        )
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    return {"ok": True, "profile": profile.name, "email": profile.email}


@app.post("/api/profiles/{name}/rename")
def api_rename_profile(name: str, req: RenameRequest) -> dict:
    new_name = req.new_name.strip()
    if not new_name:
        raise HTTPException(status_code=400, detail="New name cannot be empty.")
    if not rename_profile(name, new_name):
        raise HTTPException(status_code=404, detail=f"Profile '{name}' not found.")
    return {"ok": True, "old_name": name, "new_name": new_name}


@app.delete("/api/profiles/{name}")
def api_delete_profile(name: str) -> dict:
    if not delete_profile(name):
        raise HTTPException(status_code=404, detail=f"Profile '{name}' not found.")
    return {"ok": True, "deleted": name}


@app.post("/api/import")
def api_import_profile(req: ImportRequest) -> dict:
    name = req.name.strip()
    if not name:
        raise HTTPException(status_code=400, detail="Profile name cannot be empty.")
    if req.source == "desktop":
        payload = read_desktop_auth()
        if not payload:
            raise HTTPException(status_code=404, detail="No Antigravity Desktop credentials found.")
    else:
        payload = get_system_token()
        if not payload:
            raise HTTPException(status_code=404, detail="No active Antigravity CLI credentials found.")
    profile = Profile.from_token_payload(name, payload)
    save_profile(profile)
    return {"ok": True, "profile": profile.name, "email": profile.email}


@app.post("/api/desktop/restart")
def api_restart_desktop() -> dict:
    ok = restart_desktop(launch_if_stopped=True)
    return {"ok": ok}


@app.get("/api/history")
def api_history(limit: int = 50) -> dict:
    return {"history": get_switch_history(limit=limit)}


def run_web_server(host: str = "127.0.0.1", port: int = 8765, open_browser: bool = True) -> None:
    """Start the local FastAPI Web UI server."""
    url = f"http://{host}:{port}"
    if open_browser:
        def _open() -> None:
            time.sleep(0.6)
            try:
                webbrowser.open(url)
            except Exception:
                pass
        threading.Thread(target=_open, daemon=True).start()

    uvicorn.run(app, host=host, port=port, log_level="warning")
