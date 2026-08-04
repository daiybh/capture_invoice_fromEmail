import io
import json
import os
import shutil
import sys
import tempfile
import time
import traceback
from contextlib import redirect_stdout
from email.parser import BytesParser
from email.policy import default as default_email_policy
from functools import partial
from http import HTTPStatus
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from DownFromEmail import download_pdfs_from_email
from merge_pdfs import merge_all_pdfs
from validate_invoices import validate_invoices


BASE_DIR = Path(__file__).resolve().parent
JOBS_DIR = BASE_DIR / '.http_jobs'
JOB_TTL_HOURS = int(os.getenv('JOB_TTL_HOURS', '24'))
JOB_TTL_SECONDS = JOB_TTL_HOURS * 60 * 60
JOBS_DIR.mkdir(exist_ok=True)


HTML_PAGE = """<!DOCTYPE html>
<html lang="zh-CN">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>邮件发票处理台</title>
  <style>
    :root {
      --bg: #f3efe6;
      --panel: rgba(255, 252, 247, 0.92);
      --ink: #2a241f;
      --muted: #746a60;
      --accent: #1f6f5f;
      --accent-dark: #174f44;
      --line: #d8cfc3;
      --warn: #8b3a2e;
      --shadow: 0 18px 45px rgba(66, 46, 24, 0.14);
    }

    * { box-sizing: border-box; }
    body {
      margin: 0;
      min-height: 100vh;
      color: var(--ink);
      background:
        radial-gradient(circle at top left, rgba(31, 111, 95, 0.18), transparent 32%),
        radial-gradient(circle at right 20%, rgba(205, 124, 45, 0.16), transparent 28%),
        linear-gradient(135deg, #efe7da 0%, var(--bg) 45%, #e6edf0 100%);
      font-family: "Microsoft YaHei", "Segoe UI", sans-serif;
    }

    .shell {
      width: min(1180px, calc(100vw - 32px));
      margin: 32px auto;
      display: grid;
      gap: 20px;
    }

    .hero,
    .panel {
      background: var(--panel);
      border: 1px solid rgba(255, 255, 255, 0.65);
      border-radius: 24px;
      box-shadow: var(--shadow);
      backdrop-filter: blur(10px);
    }

    .hero {
      padding: 28px;
      display: grid;
      gap: 14px;
    }

    .hero h1 {
      margin: 0;
      font-size: clamp(30px, 4vw, 46px);
      line-height: 1.05;
      letter-spacing: 0.02em;
    }

    .hero p {
      margin: 0;
      color: var(--muted);
      max-width: 780px;
      line-height: 1.7;
    }

    .grid {
      display: grid;
      gap: 20px;
      grid-template-columns: 1.08fr 0.92fr;
    }

    .panel {
      padding: 22px;
    }

    .actions {
      display: grid;
      gap: 14px;
    }

    .action-card {
      border: 1px solid var(--line);
      border-radius: 18px;
      padding: 18px;
      display: grid;
      gap: 12px;
      background: rgba(255, 255, 255, 0.5);
    }

    .action-card h2,
    .panel h2 {
      margin: 0;
      font-size: 20px;
    }

    .action-card p,
    .caption {
      margin: 0;
      color: var(--muted);
      line-height: 1.6;
    }

    .row {
      display: flex;
      gap: 12px;
      flex-wrap: wrap;
      align-items: center;
    }

    .pill {
      display: inline-flex;
      align-items: center;
      min-height: 44px;
      padding: 0 14px;
      border-radius: 14px;
      border: 1px solid var(--line);
      background: rgba(255,255,255,0.76);
      color: var(--muted);
    }

    .field {
      display: grid;
      gap: 8px;
    }

    .field span {
      font-size: 13px;
      font-weight: 700;
      color: var(--muted);
      letter-spacing: 0.02em;
    }

    input {
      width: 100%;
      border: 1px solid var(--line);
      border-radius: 14px;
      padding: 11px 14px;
      font: inherit;
      color: var(--ink);
      background: rgba(255,255,255,0.86);
    }

    button {
      appearance: none;
      border: 0;
      border-radius: 999px;
      padding: 12px 18px;
      color: white;
      background: linear-gradient(135deg, var(--accent) 0%, #2e8d78 100%);
      font-size: 15px;
      font-weight: 700;
      cursor: pointer;
      transition: transform 140ms ease, box-shadow 140ms ease, opacity 140ms ease;
      box-shadow: 0 10px 24px rgba(31, 111, 95, 0.25);
    }

    button:hover { transform: translateY(-1px); }
    button:disabled { opacity: 0.55; cursor: wait; transform: none; }

    .stats {
      display: grid;
      gap: 14px;
      grid-template-columns: repeat(3, minmax(0, 1fr));
    }

    .stat {
      padding: 16px;
      border-radius: 18px;
      background: linear-gradient(180deg, rgba(255,255,255,0.78), rgba(243,239,230,0.72));
      border: 1px solid var(--line);
    }

    .stat strong {
      display: block;
      font-size: 30px;
      margin-bottom: 6px;
    }

    .preview-list {
      margin: 12px 0 0;
      padding-left: 18px;
      display: grid;
      gap: 8px;
      max-height: 260px;
      overflow: auto;
    }

    pre {
      margin: 0;
      padding: 16px;
      border-radius: 18px;
      background: #201c19;
      color: #efe7da;
      min-height: 320px;
      max-height: 640px;
      overflow: auto;
      line-height: 1.5;
      font-size: 13px;
      white-space: pre-wrap;
      word-break: break-word;
    }

    .status {
      color: var(--warn);
      min-height: 24px;
      font-weight: 700;
    }

    @media (max-width: 900px) {
      .grid { grid-template-columns: 1fr; }
      .stats { grid-template-columns: 1fr; }
      .shell { width: min(100vw - 20px, 1180px); margin: 18px auto; }
      .hero, .panel { padding: 18px; border-radius: 20px; }
    }
  </style>
</head>
<body>
  <main class="shell">
    <section class="hero">
      <div class="caption">本地目录模式</div>
      <h1>邮件发票处理台</h1>
      <p>浏览器负责选择并写入你的本地目录，HTTP 服务只负责抓邮件、校验和合并。这样就不会再把浏览器本地路径误当成服务端路径。</p>
    </section>

    <section class="grid">
      <section class="panel actions">
        <div class="action-card">
          <h2>1. 下载邮箱附件到本地目录</h2>
          <p>先在浏览器里选择一个本地保存目录。服务端抓取邮件附件后，页面会把 PDF 写入这个目录。</p>
          <div class="row">
            <button id="pickDownloadDirButton" type="button">选择本地保存目录</button>
            <div class="pill" id="downloadDirLabel">未选择目录</div>
          </div>
          <p class="caption" id="downloadFallbackHint" style="display:none;">当前浏览器不支持本地目录写入。你仍然可以下载邮件附件，然后在下方“结果文件”里逐个点击保存。</p>
          <button data-action="download">开始下载 PDF</button>
        </div>

        <div class="action-card">
          <h2>2. 校验本地目录中的发票</h2>
          <p>选择本地目录后，页面会读取其中的 PDF，上传给服务端校验，再把无效文件移到本地目录下的 unuseful 子目录。</p>
          <div class="row">
            <button id="pickValidateDirButton" type="button">选择待校验目录</button>
            <div class="pill" id="validateDirLabel">未选择目录</div>
          </div>
          <label class="field" id="validateFileField" style="display:none;">
            <span>或直接选择 PDF 文件</span>
            <input id="validateFileInput" type="file" accept=".pdf,application/pdf" multiple>
          </label>
          <button data-action="validate">校验并整理</button>
        </div>

        <div class="action-card">
          <h2>3. 合并本地目录中的 PDF</h2>
          <p>选择本地目录后，页面会上传其中的 PDF，服务端生成合并结果，再写回本地目录下的 merged 子目录。</p>
          <div class="row">
            <button id="pickMergeDirButton" type="button">选择待合并目录</button>
            <div class="pill" id="mergeDirLabel">未选择目录</div>
          </div>
          <label class="field" id="mergeFileField" style="display:none;">
            <span>或直接选择 PDF 文件</span>
            <input id="mergeFileInput" type="file" accept=".pdf,application/pdf" multiple>
          </label>
          <label class="field">
            <span>输出文件名</span>
            <input id="mergeOutputFilename" value="merged.pdf" placeholder="例如：2026-08.pdf">
          </label>
          <button data-action="merge">执行合并</button>
        </div>

        <div class="status" id="statusText"></div>
      </section>

      <section class="panel">
        <h2>运行日志</h2>
        <p class="caption">服务端日志、返回结果，以及本地文件写入状态都会显示在这里。</p>
        <pre id="logOutput">等待操作...</pre>
        <h2 style="margin-top:18px;">结果文件</h2>
        <p class="caption">如果当前浏览器不能直接写本地目录，可以从这里手动下载结果文件。</p>
        <ul class="preview-list" id="resultLinks">
          <li>暂无结果文件</li>
        </ul>
      </section>
    </section>

    <section class="panel">
      <h2>本地目录概览</h2>
      <p class="caption">这里展示你在浏览器中选中的本地目录和扫描到的 PDF 文件。需要使用支持 File System Access API 的 Chromium 浏览器。</p>
      <div class="stats">
        <div class="stat"><strong id="downloadCount">0</strong><span>下载目录现有 PDF</span></div>
        <div class="stat"><strong id="validateCount">0</strong><span>待校验 PDF</span></div>
        <div class="stat"><strong id="mergeCount">0</strong><span>待合并 PDF</span></div>
      </div>
      <ul class="preview-list" id="previewList">
        <li>还没有选择本地目录</li>
      </ul>
    </section>
  </main>

  <script>
    const statusText = document.getElementById('statusText');
    const logOutput = document.getElementById('logOutput');
    const previewList = document.getElementById('previewList');
    const resultLinks = document.getElementById('resultLinks');
    const buttons = Array.from(document.querySelectorAll('button[data-action]'));

    const state = {
      downloadDirHandle: null,
      validateDirHandle: null,
      mergeDirHandle: null,
      downloadFiles: [],
      validateFiles: [],
      mergeFiles: []
    };

    function supportsFsAccess() {
      return typeof window.showDirectoryPicker === 'function';
    }

    function supportsFallbackFileSelection() {
      return true;
    }

    function isUserAbort(error) {
      return error && (error.name === 'AbortError' || String(error).includes('AbortError'));
    }

    function showInfo(message) {
      statusText.textContent = message;
    }

    function setBusy(isBusy, message = '') {
      buttons.forEach((button) => {
        button.disabled = isBusy;
      });
      document.getElementById('pickDownloadDirButton').disabled = isBusy;
      document.getElementById('pickValidateDirButton').disabled = isBusy;
      document.getElementById('pickMergeDirButton').disabled = isBusy;
      statusText.textContent = message;
    }

    async function pickDirectory(kind) {
      if (!supportsFsAccess()) {
        throw new Error('当前浏览器不支持本地目录读写，请使用新版 Edge 或 Chrome 打开 http://127.0.0.1:8000');
      }

      showInfo('正在打开目录选择器...');
      const dirHandle = await window.showDirectoryPicker({ mode: 'readwrite' });
      showInfo(`已选择目录 ${dirHandle.name}，正在读取 PDF 列表...`);

      const permission = await dirHandle.requestPermission({ mode: 'readwrite' });
      if (permission !== 'granted') {
        throw new Error(`目录权限未授予: ${dirHandle.name}`);
      }

      setDirectoryLabel(kind, dirHandle.name, '正在扫描...');
      const files = await listTopLevelPdfs(dirHandle);
      applyDirectorySelection(kind, dirHandle, files);
      return files;
    }

    function setDirectoryLabel(kind, dirName, suffix = '') {
      const text = suffix ? `${dirName} ${suffix}` : dirName;
      if (kind === 'download') {
        document.getElementById('downloadDirLabel').textContent = text;
      }
      if (kind === 'validate') {
        document.getElementById('validateDirLabel').textContent = text;
      }
      if (kind === 'merge') {
        document.getElementById('mergeDirLabel').textContent = text;
      }
    }

    function applyDirectorySelection(kind, dirHandle, files) {
      if (kind === 'download') {
        state.downloadDirHandle = dirHandle;
        state.downloadFiles = files;
        setDirectoryLabel(kind, dirHandle.name, `(${files.length} 个 PDF)`);
        document.getElementById('downloadCount').textContent = files.length;
        renderPreview(files, `下载保存目录: ${dirHandle.name}`);
      }

      if (kind === 'validate') {
        state.validateDirHandle = dirHandle;
        state.validateFiles = files;
        setDirectoryLabel(kind, dirHandle.name, `(${files.length} 个 PDF)`);
        document.getElementById('validateCount').textContent = files.length;
        renderPreview(files, `待校验目录: ${dirHandle.name}`);
      }

      if (kind === 'merge') {
        state.mergeDirHandle = dirHandle;
        state.mergeFiles = files;
        setDirectoryLabel(kind, dirHandle.name, `(${files.length} 个 PDF)`);
        document.getElementById('mergeCount').textContent = files.length;
        renderPreview(files, `待合并目录: ${dirHandle.name}`);
      }

      appendLog(`已选择目录: ${dirHandle.name}\n识别到 PDF 数量: ${files.length}`);
      showInfo(`已选择目录 ${dirHandle.name}，识别到 ${files.length} 个 PDF`);
    }

    async function listTopLevelPdfs(dirHandle) {
      const items = [];
      for await (const [name, handle] of dirHandle.entries()) {
        if (handle.kind === 'file' && name.toLowerCase().endsWith('.pdf')) {
          items.push({ name, handle });
        }
      }
      items.sort((left, right) => left.name.localeCompare(right.name, 'zh-CN'));
      return items;
    }

    function renderPreview(items, title) {
      if (!items.length) {
        previewList.innerHTML = `<li>${title} 中没有 PDF</li>`;
        return;
      }

      previewList.innerHTML = [`<li><strong>${title}</strong></li>`]
        .concat(items.slice(0, 30).map((item) => `<li>${item.name}</li>`))
        .join('');
    }

    function renderResultLinks(items, title) {
      if (!Array.isArray(items) || !items.length) {
        resultLinks.innerHTML = '<li>暂无结果文件</li>';
        return;
      }

      resultLinks.innerHTML = [`<li><strong>${title}</strong></li>`]
        .concat(items.map((item) => `<li><a href="/files?path=${encodeURIComponent(item.path)}" target="_blank" rel="noreferrer">${item.name}</a></li>`))
        .join('');
    }

    function normalizeSelectedFiles(fileList) {
      return Array.from(fileList || [])
        .filter((file) => file.name.toLowerCase().endsWith('.pdf'))
        .map((file) => ({ name: file.name, file }));
    }

    function appendLog(message) {
      const current = logOutput.textContent && logOutput.textContent !== '等待操作...'
        ? `${logOutput.textContent}\n\n`
        : '';
      logOutput.textContent = `${current}${message}`;
    }

    async function buildFormData(fileEntries) {
      const formData = new FormData();
      for (const entry of fileEntries) {
        const file = entry.file || await entry.handle.getFile();
        formData.append('files', file, entry.name);
      }
      return formData;
    }

    async function postJson(url, payload) {
      const response = await fetch(url, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload)
      });
      return parseResponse(response);
    }

    async function postFormData(url, formData) {
      const response = await fetch(url, {
        method: 'POST',
        body: formData
      });
      return parseResponse(response);
    }

    async function parseResponse(response) {
      const data = await response.json();
      if (!response.ok || !data.ok) {
        throw new Error(data.traceback || data.error || '请求失败');
      }
      return data;
    }

    async function fetchFileBlob(serverPath) {
      const response = await fetch(`/files?path=${encodeURIComponent(serverPath)}`);
      if (!response.ok) {
        throw new Error(`读取服务端文件失败: ${serverPath}`);
      }
      return response.blob();
    }

    async function writeBlobToDirectory(dirHandle, fileName, blob) {
      const fileHandle = await dirHandle.getFileHandle(fileName, { create: true });
      const writable = await fileHandle.createWritable();
      await writable.write(blob);
      await writable.close();
    }

    async function ensureSubdirectory(dirHandle, subdirName) {
      return dirHandle.getDirectoryHandle(subdirName, { create: true });
    }

    async function moveFileToSubdirectory(dirHandle, fileName, subdirName) {
      const sourceHandle = await dirHandle.getFileHandle(fileName);
      const sourceFile = await sourceHandle.getFile();
      const targetDir = await ensureSubdirectory(dirHandle, subdirName);
      const targetHandle = await targetDir.getFileHandle(fileName, { create: true });
      const writable = await targetHandle.createWritable();
      await writable.write(sourceFile);
      await writable.close();
      await dirHandle.removeEntry(fileName);
    }

    function stringifyResult(result) {
      return JSON.stringify(result, null, 2);
    }

    async function runDownload() {
      const data = await postJson('/api/download', {});
      renderResultLinks(data.result.downloaded_files || [], '下载得到的 PDF');

      if (supportsFsAccess()) {
        if (!state.downloadDirHandle) {
          throw new Error('请先选择本地保存目录');
        }

        for (const item of data.result.downloaded_files) {
          const blob = await fetchFileBlob(item.path);
          await writeBlobToDirectory(state.downloadDirHandle, item.name, blob);
        }

        state.downloadFiles = await listTopLevelPdfs(state.downloadDirHandle);
        document.getElementById('downloadCount').textContent = state.downloadFiles.length;
        statusText.textContent = `下载完成，已写入 ${data.result.downloaded_count} 个 PDF 到本地目录`;
      } else {
        statusText.textContent = `下载完成，共 ${data.result.downloaded_count} 个 PDF，可在“结果文件”中手动下载`;
      }
      logOutput.textContent = `${data.logs || '无额外输出'}\n\n结果:\n${stringifyResult(data.result)}`;
    }

    async function runValidate() {
      if (supportsFsAccess()) {
        if (!state.validateDirHandle) {
          throw new Error('请先选择待校验目录');
        }
      } else if (!state.validateFiles.length) {
        throw new Error('请先选择待校验的 PDF 文件');
      }

      const formData = await buildFormData(state.validateFiles);
      const data = await postFormData('/api/validate-local', formData);
      const invalidNames = data.result.invalid_names || [];

      if (supportsFsAccess()) {
        for (const fileName of invalidNames) {
          await moveFileToSubdirectory(state.validateDirHandle, fileName, 'unuseful');
        }

        state.validateFiles = await listTopLevelPdfs(state.validateDirHandle);
        document.getElementById('validateCount').textContent = state.validateFiles.length;
        renderPreview(state.validateFiles, `待校验目录: ${state.validateDirHandle.name}`);
        statusText.textContent = `校验完成，已在本地目录中移动 ${invalidNames.length} 个无效 PDF`;
      } else {
        renderResultLinks([], '结果文件');
        renderPreview(state.validateFiles, `待校验文件: 共 ${state.validateFiles.length} 个`);
        statusText.textContent = `校验完成，无效 PDF ${invalidNames.length} 个；详情见日志区`;
      }
      logOutput.textContent = `${data.logs || '无额外输出'}\n\n结果:\n${stringifyResult(data.result)}`;
    }

    async function runMerge() {
      if (supportsFsAccess()) {
        if (!state.mergeDirHandle) {
          throw new Error('请先选择待合并目录');
        }
      } else if (!state.mergeFiles.length) {
        throw new Error('请先选择待合并的 PDF 文件');
      }

      const formData = await buildFormData(state.mergeFiles);
      formData.append('outputFilename', document.getElementById('mergeOutputFilename').value.trim() || 'merged.pdf');
      const data = await postFormData('/api/merge-local', formData);
      const invalidNames = data.result.invalid_names || [];
      const outputFile = data.result.output_file && data.result.output_file[0];
      if (!outputFile) {
        throw new Error('服务端没有返回合并结果文件');
      }

      renderResultLinks(data.result.output_file || [], '合并输出文件');

      if (supportsFsAccess()) {
        for (const fileName of invalidNames) {
          await moveFileToSubdirectory(state.mergeDirHandle, fileName, 'unuseful');
        }

        const blob = await fetchFileBlob(outputFile.path);
        const mergedDir = await ensureSubdirectory(state.mergeDirHandle, 'merged');
        await writeBlobToDirectory(mergedDir, outputFile.name, blob);
        state.mergeFiles = await listTopLevelPdfs(state.mergeDirHandle);
        document.getElementById('mergeCount').textContent = state.mergeFiles.length;
        renderPreview(state.mergeFiles, `待合并目录: ${state.mergeDirHandle.name}`);
        statusText.textContent = `已先校验再合并；无效 PDF ${invalidNames.length} 个已移入 unuseful，合并结果已写入 ${state.mergeDirHandle.name}/merged/${outputFile.name}`;
      } else {
        statusText.textContent = `已先校验再合并；无效 PDF ${invalidNames.length} 个，合并结果请在“结果文件”中下载 ${outputFile.name}`;
      }

      logOutput.textContent = `${data.logs || '无额外输出'}\n\n结果:\n${stringifyResult(data.result)}`;
    }

    async function runAction(action) {
      setBusy(true, '处理中，请稍候...');
      logOutput.textContent = '执行中...';
      try {
        if (action === 'download') {
          await runDownload();
        } else if (action === 'validate') {
          await runValidate();
        } else if (action === 'merge') {
          await runMerge();
        }
      } catch (error) {
        logOutput.textContent = String(error);
        statusText.textContent = '操作失败';
      } finally {
        setBusy(false, statusText.textContent);
      }
    }

    document.getElementById('pickDownloadDirButton').addEventListener('click', async () => {
      try {
        await pickDirectory('download');
      } catch (error) {
        if (isUserAbort(error)) {
          statusText.textContent = '已取消选择下载目录';
          return;
        }
        logOutput.textContent = `选择下载目录失败:\n${String(error)}`;
        statusText.textContent = String(error);
      }
    });

    document.getElementById('pickValidateDirButton').addEventListener('click', async () => {
      try {
        await pickDirectory('validate');
      } catch (error) {
        if (isUserAbort(error)) {
          statusText.textContent = '已取消选择待校验目录';
          return;
        }
        logOutput.textContent = `选择待校验目录失败:\n${String(error)}`;
        statusText.textContent = String(error);
      }
    });

    document.getElementById('pickMergeDirButton').addEventListener('click', async () => {
      try {
        await pickDirectory('merge');
      } catch (error) {
        if (isUserAbort(error)) {
          statusText.textContent = '已取消选择待合并目录';
          return;
        }
        logOutput.textContent = `选择待合并目录失败:\n${String(error)}`;
        statusText.textContent = String(error);
      }
    });

    buttons.forEach((button) => {
      button.addEventListener('click', () => runAction(button.dataset.action));
    });

    document.getElementById('validateFileInput').addEventListener('change', (event) => {
      state.validateFiles = normalizeSelectedFiles(event.target.files);
      document.getElementById('validateCount').textContent = state.validateFiles.length;
      document.getElementById('validateDirLabel').textContent = `已选择 ${state.validateFiles.length} 个文件`;
      renderPreview(state.validateFiles, '待校验文件');
      appendLog(`已选择待校验文件: ${state.validateFiles.length} 个 PDF`);
    });

    document.getElementById('mergeFileInput').addEventListener('change', (event) => {
      state.mergeFiles = normalizeSelectedFiles(event.target.files);
      document.getElementById('mergeCount').textContent = state.mergeFiles.length;
      document.getElementById('mergeDirLabel').textContent = `已选择 ${state.mergeFiles.length} 个文件`;
      renderPreview(state.mergeFiles, '待合并文件');
      appendLog(`已选择待合并文件: ${state.mergeFiles.length} 个 PDF`);
    });

    if (!supportsFsAccess()) {
      document.getElementById('downloadFallbackHint').style.display = 'block';
      document.getElementById('validateFileField').style.display = 'grid';
      document.getElementById('mergeFileField').style.display = 'grid';
      document.getElementById('pickDownloadDirButton').style.display = 'none';
      document.getElementById('pickValidateDirButton').style.display = 'none';
      document.getElementById('pickMergeDirButton').style.display = 'none';
      document.getElementById('downloadDirLabel').textContent = '将通过结果链接下载';
      document.getElementById('validateDirLabel').textContent = '请直接选择 PDF 文件';
      document.getElementById('mergeDirLabel').textContent = '请直接选择 PDF 文件';
      statusText.textContent = '当前浏览器不支持本地目录读写，已切换到文件上传模式';
    }
  </script>
</body>
</html>
"""


def run_action(action):
    buffer = io.StringIO()
    with redirect_stdout(buffer):
        result = action()
    return result, buffer.getvalue()


def cleanup_old_jobs(root_dir=JOBS_DIR, ttl_seconds=JOB_TTL_SECONDS):
    now = time.time()
    if not root_dir.exists():
        return []

    removed_dirs = []
    for child in root_dir.iterdir():
        if not child.is_dir():
            continue
        try:
            age_seconds = now - child.stat().st_mtime
            if age_seconds >= ttl_seconds:
                shutil.rmtree(child, ignore_errors=False)
                removed_dirs.append(str(child))
        except FileNotFoundError:
            continue
        except OSError:
            continue

    return removed_dirs


def create_job_dir(prefix):
    cleanup_old_jobs()
    return Path(tempfile.mkdtemp(prefix=prefix, dir=str(JOBS_DIR)))


def sanitize_filename(file_name):
    return Path(file_name).name or 'upload.pdf'


def make_file_links(paths):
    links = []
    for raw_path in paths:
        path = Path(raw_path)
        if path.exists() and path.is_file():
            links.append({'name': path.name, 'path': str(path)})
    return links


def save_uploaded_files(files, target_dir):
    saved_paths = []
    used_names = set()

    for index, file_item in enumerate(files):
        base_name = sanitize_filename(file_item['filename'])
        name_root = Path(base_name).stem
        suffix = Path(base_name).suffix or '.pdf'
        final_name = base_name
        cursor = 1
        while final_name.lower() in used_names:
            final_name = f'{name_root}_{cursor}{suffix}'
            cursor += 1
        used_names.add(final_name.lower())

        target_path = target_dir / final_name
        target_path.write_bytes(file_item['content'])
        saved_paths.append(str(target_path))

    return saved_paths


class InvoiceHandler(SimpleHTTPRequestHandler):
    def __init__(self, *args, directory=None, **kwargs):
        super().__init__(*args, directory=str(BASE_DIR), **kwargs)

    def do_GET(self):
        parsed = urlparse(self.path)
        if parsed.path == '/':
            self._send_html(HTML_PAGE)
            return
        if parsed.path == '/api/ping':
            self._send_json({'ok': True})
            return
        if parsed.path == '/files':
            query = parse_qs(parsed.query)
            target_path = query.get('path', [''])[0]
            if not target_path:
                self.send_error(HTTPStatus.BAD_REQUEST, '缺少 path 参数')
                return
            self._serve_file(target_path)
            return
        self.send_error(HTTPStatus.NOT_FOUND, '页面不存在')

    def do_POST(self):
        parsed = urlparse(self.path)
        try:
            if parsed.path == '/api/download':
                self._handle_download()
                return
            if parsed.path == '/api/validate-local':
                self._handle_validate_local()
                return
            if parsed.path == '/api/merge-local':
                self._handle_merge_local()
                return
        except Exception:
            self._send_json(
                {
                    'ok': False,
                    'error': traceback.format_exc().splitlines()[-1],
                    'traceback': traceback.format_exc(),
                },
                status=HTTPStatus.INTERNAL_SERVER_ERROR,
            )
            return

        self.send_error(HTTPStatus.NOT_FOUND, '接口不存在')

    def _handle_download(self):
        job_dir = create_job_dir('download_')
        result, logs = run_action(lambda: download_pdfs_from_email(download_dir=str(job_dir)))
        result['downloaded_files'] = make_file_links(result.get('downloaded_files', []))
        self._send_json({'ok': True, 'result': result, 'logs': logs})

    def _handle_validate_local(self):
        _, files = self._read_request_payload()
        if not files:
            raise ValueError('没有收到待校验的 PDF 文件')

        job_dir = create_job_dir('validate_')
        save_uploaded_files(files, job_dir)
        result, logs = run_action(lambda: validate_invoices(pdf_dir=str(job_dir)))
        invalid_names = [Path(item).name for item in result.get('moved_files', [])]
        result['invalid_names'] = invalid_names
        result['valid_files'] = make_file_links(result.get('valid_files', []))
        result['moved_files'] = make_file_links(result.get('moved_files', []))
        self._send_json({'ok': True, 'result': result, 'logs': logs})

    def _handle_merge_local(self):
        fields, files = self._read_request_payload()
        if not files:
            raise ValueError('没有收到待合并的 PDF 文件')

        output_filename = str(fields.get('outputFilename', 'merged.pdf')).strip() or 'merged.pdf'
        job_dir = create_job_dir('merge_')
        save_uploaded_files(files, job_dir)
        validation_result, validation_logs = run_action(lambda: validate_invoices(pdf_dir=str(job_dir)))
        invalid_names = [Path(item).name for item in validation_result.get('moved_files', [])]
        result, merge_logs = run_action(
            lambda: merge_all_pdfs(pdf_dir=str(job_dir), output_filename=output_filename)
        )
        result['invalid_names'] = invalid_names
        result['validation'] = {
            'valid_count': validation_result.get('valid_count', 0),
            'invalid_count': validation_result.get('invalid_count', 0),
            'errors': validation_result.get('errors', []),
        }
        result['output_file'] = make_file_links([result['output_path']]) if result.get('output_path') else []
        combined_logs = validation_logs
        if merge_logs:
            combined_logs = f"{combined_logs}\n{merge_logs}" if combined_logs else merge_logs
        self._send_json({'ok': True, 'result': result, 'logs': combined_logs})

    def _read_request_payload(self):
        content_length = int(self.headers.get('Content-Length', '0'))
        raw_body = self.rfile.read(content_length) if content_length > 0 else b''
        content_type = self.headers.get('Content-Type', '')

        if 'application/json' in content_type:
            if not raw_body:
                return {}, []
            return json.loads(raw_body.decode('utf-8')), []

        if 'multipart/form-data' in content_type:
            mime_message = (
                f'Content-Type: {content_type}\r\nMIME-Version: 1.0\r\n\r\n'.encode('utf-8')
                + raw_body
            )
            message = BytesParser(policy=default_email_policy).parsebytes(mime_message)
            fields = {}
            files = []

            if message.is_multipart():
                for part in message.iter_parts():
                    if part.get_content_disposition() != 'form-data':
                        continue

                    field_name = part.get_param('name', header='content-disposition') or ''
                    file_name = part.get_filename()
                    payload = part.get_payload(decode=True) or b''

                    if file_name:
                        files.append(
                            {
                                'field': field_name,
                                'filename': file_name,
                                'content': payload,
                            }
                        )
                    else:
                        fields[field_name] = payload.decode('utf-8').strip()

            return fields, files

        return {}, []

    def _serve_file(self, target_path):
        file_path = Path(target_path).expanduser().resolve()
        if not file_path.exists() or not file_path.is_file():
            self.send_error(HTTPStatus.NOT_FOUND, '文件不存在')
            return

        try:
            content = file_path.read_bytes()
        except OSError as exc:
            self.send_error(HTTPStatus.INTERNAL_SERVER_ERROR, str(exc))
            return

        self.send_response(HTTPStatus.OK)
        self.send_header('Content-Type', self.guess_type(str(file_path)))
        self.send_header('Content-Length', str(len(content)))
        self.send_header('Content-Disposition', f'inline; filename="{file_path.name}"')
        self.end_headers()
        self.wfile.write(content)

    def _send_json(self, payload, status=HTTPStatus.OK):
        body = json.dumps(payload, ensure_ascii=False).encode('utf-8')
        self.send_response(status)
        self.send_header('Content-Type', 'application/json; charset=utf-8')
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _send_html(self, html, status=HTTPStatus.OK):
        body = html.encode('utf-8')
        self.send_response(status)
        self.send_header('Content-Type', 'text/html; charset=utf-8')
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format, *args):
        sys.stdout.write('%s - - [%s] %s\n' % (self.address_string(), self.log_date_time_string(), format % args))


def main(host=None, port=None):
    host = host or os.getenv('HOST', '0.0.0.0')
    port = port or int(os.getenv('PORT', '8000'))
    cleanup_old_jobs()
    handler = partial(InvoiceHandler, directory=str(BASE_DIR))
    server = ThreadingHTTPServer((host, port), handler)
    print(f'服务已启动: http://{host}:{port}')
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print('\n服务已停止')
    finally:
        server.server_close()


if __name__ == '__main__':
    main()