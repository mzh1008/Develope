/**
============================================================================
main.js — 通用交互功能
============================================================================
这个文件包含网站中所有页面的通用交互逻辑。

对中文系同学的理解指南：
  JavaScript 是让网页"动起来"的语言。
  HTML 是网页的结构（骨架），CSS 是网页的样式（皮肤），
  JavaScript 是网页的行为（肌肉）——让按钮能点击、菜单能展开。

  JavaScript 和 Python 都是编程语言，但有几个关键区别：
  - Python 在服务器上运行（后端），JS 在用户浏览器中运行（前端）
  - Python 用缩进表示代码块，JS 用花括号 {}
  - Python 用 snake_case 命名，JS 习惯用 camelCase 命名

事件驱动编程：
  JS 的核心思想是"等事情发生，然后做反应"。
  比如："等用户点击这个按钮，然后把菜单打开"。
  这种编程模式叫"事件驱动"（Event-driven）。
*/

// ============================================================================
// 1. 导航栏汉堡菜单
// ============================================================================
// DOMContentLoaded 是一个特殊事件，表示"整个 HTML 已经加载完毕"
// 在 HTML 完全加载之前操作元素会失败（因为元素还没出现），
// 所以我们要等这个事件触发后再执行代码。
document.addEventListener('DOMContentLoaded', function () {
    const navToggle = document.getElementById('navToggle');
    const navMenu = document.getElementById('navMenu');

    if (navToggle && navMenu) {
        // addEventListener 的意思是"监听某个事件"
        // 第一个参数是事件名（'click' = 鼠标点击），
        // 第二个参数是事件发生后要执行的函数（又叫"回调函数" Callback）
        navToggle.addEventListener('click', function () {
            // classList.toggle() 就像开关：
            // 如果菜单有 'active' 类就移除它（关闭菜单），
            // 如果没有就添加它（打开菜单）
            navMenu.classList.toggle('active');
        });

        // 点击菜单项后自动关闭菜单（手机上体验更好）
        navMenu.querySelectorAll('a').forEach(function (link) {
            link.addEventListener('click', function () {
                navMenu.classList.remove('active');
            });
        });
    }
});

// ============================================================================
// 2. 闪现消息自动消失
// ============================================================================
// 提示消息在 5 秒后自动淡出消失，不需要用户手动关闭
document.addEventListener('DOMContentLoaded', function () {
    const flashMessages = document.querySelectorAll('.flash-message');
    flashMessages.forEach(function (msg) {
        // setTimeout 是 JS 内置的定时器函数
        // 第一个参数：要执行的函数，第二个参数：等待多少毫秒
        // 5000 毫秒 = 5 秒
        setTimeout(function () {
            // 淡出动画：逐步降低透明度
            msg.style.transition = 'opacity 0.5s ease';
            msg.style.opacity = '0';
            // 动画结束后从页面中移除元素
            // transitionend 事件在 CSS 过渡动画完成时触发
            msg.addEventListener('transitionend', function () {
                msg.remove();
            });
        }, 5000);
    });
});

// ============================================================================
// 3. 音频录制功能（基于 MediaRecorder API）
// ============================================================================
// MediaRecorder 是浏览器内置的录音 API，调用麦克风录音不需要装插件。
//
// 【2026-11-01 重写】原来的实现有几个会把"录音录丢"的毛病，一并修掉：
//   1. 停止录音后立刻切断麦克风，部分浏览器（Safari/Firefox）最后一段数据
//      还没交给页面就被掐断 → 录出来的文件时长变短甚至 0 字节。现在改成
//      在 stop 事件回调里再释放麦克风。
//   2. 只试 audio/webm、audio/mp4 两种格式，都不支持时构造函数抛错，弹窗却
//      说"无法访问麦克风"，误导用户。现在按候选表逐个探测，实在不行交给
//      浏览器自己决定。
//   3. 录完不校验内容：手一抖点两下就录了个 0 字节的空文件，后端也照存。
//      现在太短/太小直接提示重录，不占用文件也不算一次提交。
//   4. 全局单例 mediaRecorder：一页里有多个录音区（多音字）会互相打架。
//      现在每个录音区各自一份状态（WeakMap），互不影响。
//   5. 录完没有任何反馈：不知道录到没录到、录了多久、能不能听。现在有
//      计时、音量条、试听播放器和「删除重录」。
//   6. 页面 http 打开（手机连局域网 IP 就是这种情况）时浏览器根本不允许
//      调用麦克风，原来只会抛一句看不懂的 TypeError。现在提前检测并说明
//      原因与解决办法。
//
// 页面上可用的钩子（都在录音区容器内按类名找，缺哪个就跳过哪个）：
//   .record-btn            开始/停止按钮
//   .record-timer          计时显示
//   .record-level > i      音量条填充
//   .record-status         状态文字
//   .record-holder         试听播放器容器（由本文件生成）
//   input[name="audio_file"]  录音/选择的文件最终放进这里等表单提交

const REC_MAX_SECONDS = 120;      // 单条录音上限（超时自动停）
const REC_MIN_MS = 400;           // 短于这个时长视为误触
const REC_MIN_BYTES = 512;        // 小于这个体积视为空录音
const REC_MIME_CANDIDATES = [
    'audio/webm;codecs=opus',
    'audio/webm',
    'audio/ogg;codecs=opus',
    'audio/ogg',
    'audio/mp4'                   // Safari 只认这个
];

// 每个录音区的状态：{ recorder, chunks, stream, timerId, rafId, ctx, startedAt, mime }
const recStates = new WeakMap();

/** 找录音区容器：优先 .record-area，其次所在表单，最后退到 document */
function recRoot(el) {
    if (!el) return document;
    const node = el.currentTarget || el;
    if (!node.closest) return document;
    return node.closest('.record-area') || node.closest('form') || document;
}

function recState(root) {
    let st = recStates.get(root);
    if (!st) {
        st = { recorder: null, chunks: [], stream: null, timerId: null,
               rafId: null, ctx: null, startedAt: 0, mime: '' };
        recStates.set(root, st);
    }
    return st;
}

function recIsRecording(root) {
    const st = recStates.get(root);
    return !!(st && st.recorder && st.recorder.state === 'recording');
}

function recFormatTime(seconds) {
    const s = Math.max(0, Math.floor(seconds));
    return String(Math.floor(s / 60)).padStart(2, '0') + ':' +
           String(s % 60).padStart(2, '0');
}

/** 状态文字（没有 .record-status 就静默跳过） */
function recSay(root, text, kind) {
    const el = root.querySelector('.record-status');
    if (!el) return;
    el.textContent = text || '';
    el.className = 'record-status' + (kind ? ' is-' + kind : '');
    el.hidden = !text;
}

/** 挑一个浏览器支持的录音格式 */
function recPickMime() {
    if (typeof MediaRecorder === 'undefined') return '';
    if (typeof MediaRecorder.isTypeSupported !== 'function') return '';
    for (const m of REC_MIME_CANDIDATES) {
        try {
            if (MediaRecorder.isTypeSupported(m)) return m;
        } catch (e) { /* 某些浏览器对带 codecs 的写法会抛错，忽略 */ }
    }
    return '';   // 空串 = 交给浏览器决定
}

/** 由 MIME 推扩展名（后端只收 wav/mp3/m4a/ogg/webm/aac） */
function recExtFor(mime) {
    const m = (mime || '').toLowerCase();
    if (m.includes('webm')) return 'webm';
    if (m.includes('ogg')) return 'ogg';
    if (m.includes('mp4') || m.includes('m4a') || m.includes('aac')) return 'm4a';
    if (m.includes('wav') || m.includes('wave')) return 'wav';
    if (m.includes('mpeg') || m.includes('mp3')) return 'mp3';
    return 'webm';
}

/**
 * 判断当前页面能不能调麦克风。
 * 浏览器规定：只有 HTTPS 页面或 localhost 才允许 getUserMedia。
 * 手机用 http://192.168.x.x:5000 打开时必然失败，得先把话说清楚。
 */
function recEnvProblem() {
    if (typeof navigator === 'undefined' || !navigator.mediaDevices ||
        typeof navigator.mediaDevices.getUserMedia !== 'function') {
        const secure = (typeof window !== 'undefined' && window.isSecureContext);
        if (!secure) {
            return '当前页面不是安全连接（http://），浏览器不允许调用麦克风。\n'
                 + '解决办法：用 https:// 打开本站，或在本机用 http://127.0.0.1:5000 / '
                 + 'http://localhost:5000 访问；手机上录音需要服务器配好 HTTPS。';
        }
        return '这个浏览器不支持网页录音（缺少 MediaRecorder / getUserMedia）。\n'
             + '建议改用 Chrome、Edge、Firefox 或 Safari 的较新版本。';
    }
    if (typeof MediaRecorder === 'undefined') {
        return '这个浏览器不支持网页录音（缺少 MediaRecorder）。请换用较新的浏览器。';
    }
    return '';
}

/** 把录好的文件塞进 <input type="file">，让原有表单流程照旧可用 */
function recPutFile(root, file) {
    const input = root.querySelector('input[type="file"][name="audio_file"]')
               || document.querySelector('input[type="file"][name="audio_file"]');
    if (!input) return false;
    try {
        const dt = new DataTransfer();
        dt.items.add(file);
        input.files = dt.files;
        return true;
    } catch (e) {
        // 个别浏览器不允许脚本设置 input.files，交给 getRecordedFile() 兜底
        console.warn('无法写入文件输入框，改用内存中的录音：', e);
        return false;
    }
}

/** 供页面提交时取当前录音文件（input.files 写不进去时的兜底） */
function getRecordedFile(container) {
    const root = recRoot(container);
    const st = recStates.get(root);
    return (st && st.lastFile) || null;
}

/** 在 .record-holder 里渲染试听播放器 + 删除按钮 */
function recShowPreview(root, file) {
    const holder = root.querySelector('.record-holder');
    if (!holder) return;
    recClearPreview(root);
    const url = URL.createObjectURL(file);
    holder.dataset.url = url;

    const label = document.createElement('span');
    label.className = 'record-filemeta';
    label.textContent = file.name + ' · ' + Math.max(1, Math.round(file.size / 1024)) + ' KB';

    const audio = document.createElement('audio');
    audio.controls = true;
    audio.preload = 'metadata';
    audio.src = url;
    audio.className = 'record-preview';

    const del = document.createElement('button');
    del.type = 'button';
    del.className = 'record-clear';
    del.textContent = '删除重录';
    del.addEventListener('click', function () { clearRecordedAudio(root); });

    holder.appendChild(audio);
    holder.appendChild(label);
    holder.appendChild(del);
    holder.hidden = false;
}

function recClearPreview(root) {
    const holder = root.querySelector('.record-holder');
    if (!holder) return;
    if (holder.dataset.url) {
        URL.revokeObjectURL(holder.dataset.url);
        delete holder.dataset.url;
    }
    holder.innerHTML = '';
    holder.hidden = true;
}

/** 释放麦克风、计时器、音量条、按钮状态（停止/出错都走这里收尾） */
function recTeardown(st, root) {
    if (st.timerId) { clearInterval(st.timerId); st.timerId = null; }
    if (st.rafId) { cancelAnimationFrame(st.rafId); st.rafId = null; }
    if (st.ctx) {
        try { st.ctx.close(); } catch (e) { /* 已经关了 */ }
        st.ctx = null;
    }
    if (st.stream) {
        st.stream.getTracks().forEach(function (t) { t.stop(); });
        st.stream = null;
    }
    if (root && root.querySelector) {
        const btn = root.querySelector('.record-btn');
        if (btn) {
            btn.textContent = '开始录音';
            btn.classList.remove('recording');
            btn.setAttribute('aria-pressed', 'false');
        }
        const bar = root.querySelector('.record-level > i');
        if (bar) bar.style.width = '0%';
        const lv = root.querySelector('.record-level');
        if (lv) lv.classList.remove('is-live');
    }
    st.recorder = null;
}

/** 实时音量条（没有 .record-level 就跳过） */
function recStartMeter(st, root, stream) {
    const lv = root.querySelector('.record-level');
    if (!lv) return;
    const Ctx = window.AudioContext || window.webkitAudioContext;
    if (!Ctx) return;
    try {
        st.ctx = new Ctx();
        const src = st.ctx.createMediaStreamSource(stream);
        const analyser = st.ctx.createAnalyser();
        analyser.fftSize = 1024;
        src.connect(analyser);
        const buf = new Uint8Array(analyser.fftSize);
        const bar = lv.querySelector('i');
        lv.classList.add('is-live');
        const loop = function () {
            analyser.getByteTimeDomainData(buf);
            let peak = 0;
            for (let i = 0; i < buf.length; i++) {
                const v = Math.abs(buf[i] - 128) / 128;
                if (v > peak) peak = v;
            }
            if (bar) bar.style.width = Math.min(100, Math.round(peak * 160)) + '%';
            st.rafId = requestAnimationFrame(loop);
        };
        loop();
    } catch (e) {
        console.warn('音量条不可用：', e);
    }
}

/**
 * 开始录音
 * container：录音区元素（可省略，默认页面）
 */
async function startRecording(container) {
    const root = recRoot(container);
    const st = recState(root);

    const problem = recEnvProblem();
    if (problem) {
        recSay(root, problem, 'bad');
        recSayFlash(problem);
        return false;
    }
    if (recIsRecording(root)) return true;

    const btn = root.querySelector('.record-btn');
    try {
        // 方言记音要"原声"：关掉回声消除/降噪/自动增益，避免把音质处理没了。
        // 部分设备不认这些约束会直接抛错，故失败后退回最简单的 {audio:true}。
        let stream;
        try {
            stream = await navigator.mediaDevices.getUserMedia({
                audio: { channelCount: 1, echoCancellation: false,
                         noiseSuppression: false, autoGainControl: false }
            });
        } catch (e1) {
            stream = await navigator.mediaDevices.getUserMedia({ audio: true });
        }

        const mime = recPickMime();
        st.stream = stream;
        st.chunks = [];
        st.mime = mime;
        st.cancelled = false;
        st.startedAt = (window.performance && performance.now) ? performance.now() : Date.now();

        let recorder;
        try {
            recorder = mime ? new MediaRecorder(stream, { mimeType: mime })
                            : new MediaRecorder(stream);
        } catch (e) {
            // 指定格式被拒时，退回浏览器默认格式再试一次
            recorder = new MediaRecorder(stream);
        }
        st.recorder = recorder;
        st.mime = recorder.mimeType || mime || '';

        recorder.addEventListener('dataavailable', function (event) {
            if (event.data && event.data.size > 0) st.chunks.push(event.data);
        });

        recorder.addEventListener('error', function (event) {
            console.error('录音出错：', event.error || event);
            recSay(root, '录音出错：' + ((event.error && event.error.name) || '未知原因'), 'bad');
            recTeardown(st, root);
        });

        recorder.addEventListener('stop', function () {
            const elapsed = ((window.performance && performance.now)
                             ? performance.now() : Date.now()) - st.startedAt;
            const type = recorder.mimeType || st.mime || 'audio/webm';
            const blob = new Blob(st.chunks, { type: type });
            const cancelled = st.cancelled;
            st.chunks = [];

            // 先收尾（放麦克风、停表），后面再判断这次录音能不能用
            recTeardown(st, root);
            if (cancelled) return;   // 用户点了「删除重录」，这段直接丢弃

            if (blob.size < REC_MIN_BYTES || elapsed < REC_MIN_MS) {
                recSay(root, '这次录音太短或没有声音（' +
                       recFormatTime(elapsed / 1000) + '），请重新录制。', 'bad');
                return;
            }

            const ext = recExtFor(type);
            const file = new File([blob], 'recording.' + ext, { type: type });
            st.lastFile = file;
            recPutFile(root, file);
            recShowPreview(root, file);

            const timer = root.querySelector('.record-timer');
            if (timer) {
                timer.textContent = recFormatTime(elapsed / 1000);
                timer.classList.remove('is-on');
                timer.classList.add('is-done');
            }
            recSay(root, '已录好 ' + recFormatTime(elapsed / 1000) +
                   '，可以先试听，再点下方按钮保存。', 'ok');
            root.dispatchEvent(new CustomEvent('dialect:audiochange', {
                bubbles: true,
                detail: { file: file, source: 'record', seconds: elapsed / 1000 }
            }));
        });

        recorder.start(500);   // 每 0.5 秒收一段，停止时不至于丢最后半句

        if (btn) {
            btn.textContent = '停止录音';
            btn.classList.add('recording');
            btn.setAttribute('aria-pressed', 'true');
        }
        recSay(root, '正在录音…请对着麦克风正常说话。', 'live');

        const timer = root.querySelector('.record-timer');
        if (timer) {
            timer.textContent = '00:00';
            timer.classList.add('is-on');
            timer.classList.remove('is-done');
        }

        recStartMeter(st, root, stream);

        const tick = function () {
            const now = (window.performance && performance.now) ? performance.now() : Date.now();
            const secs = (now - st.startedAt) / 1000;
            const t = root.querySelector('.record-timer');
            if (t) t.textContent = recFormatTime(secs);
            if (secs >= REC_MAX_SECONDS) {
                recSay(root, '已达到单条 ' + (REC_MAX_SECONDS / 60) + ' 分钟上限，自动停止。', 'ok');
                stopRecording(root);
            }
        };
        tick();
        st.timerId = setInterval(tick, 200);
        return true;

    } catch (error) {
        recTeardown(st, root);
        let msg = '无法访问麦克风。';
        const name = error && error.name;
        if (name === 'NotAllowedError' || name === 'SecurityError') {
            msg += '\n浏览器或系统把这个网站的麦克风权限关掉了。\n'
                 + '请在地址栏左侧的站点设置里把「麦克风」改为允许，再刷新页面重试。';
        } else if (name === 'NotFoundError' || name === 'DevicesNotFoundError') {
            msg += '\n没有检测到麦克风设备，请确认麦克风已插好/未被禁用。';
        } else if (name === 'NotReadableError') {
            msg += '\n麦克风被其它程序占用了（比如会议软件），关掉它们再试。';
        } else {
            msg += '\n错误信息：' + (error && error.message ? error.message : error);
        }
        recSay(root, msg, 'bad');
        recSayFlash(msg);
        console.error('录音错误：', error);
        return false;
    }
}

/** 兼容：状态不只在行内显示，必要时也弹一次（内容太长时只弹短句） */
function recSayFlash(msg) {
    const short = msg.split('\n')[0];
    if (short) window.alert(short);
}

/**
 * 停止录音
 */
function stopRecording(container) {
    const root = recRoot(container);
    const st = recStates.get(root);
    if (st && st.recorder && st.recorder.state === 'recording') {
        // 只喊停，真正的收尾（拼文件、放麦克风）在 stop 事件里做，
        // 否则最后一段数据可能还没送到页面就被掐断。
        st.recorder.stop();
    } else {
        if (st) recTeardown(st, root);
    }
}

/**
 * 切换录音状态（开始/停止）
 * 绑定到录音按钮的 onclick；用 event 找到所在录音区，
 * 同一页面多个录音区互不干扰。
 */
function toggleRecording(event) {
    const root = recRoot(event);
    if (recIsRecording(root)) {
        stopRecording(root);
    } else {
        startRecording(root);
    }
}

/**
 * 取消已录/已选音频：清空文件输入框、试听区和计时（不提交）
 */
function clearRecordedAudio(container) {
    const root = recRoot(container);
    const st = recState(root);
    if (st.recorder && st.recorder.state === 'recording') {
        st.cancelled = true;     // 让 stop 回调把这段录音丢掉，不要生成文件
        stopRecording(root);
    }
    st.lastFile = null;

    const input = root.querySelector('input[type="file"][name="audio_file"]')
               || document.querySelector('input[type="file"][name="audio_file"]');
    if (input) {
        try { input.value = ''; } catch (e) { /* 只读时忽略 */ }
    }
    recClearPreview(root);
    const timer = root.querySelector('.record-timer');
    if (timer) {
        timer.textContent = '00:00';
        timer.classList.remove('is-on', 'is-done');
    }
    recSay(root, '已清空，可重新录音或选择文件。', '');
    root.dispatchEvent(new CustomEvent('dialect:audiochange', {
        bubbles: true, detail: { file: null, source: 'clear' }
    }));
}

// ---- 手动选择文件时的同等待遇：显示文件名/大小 + 试听 + 体积校验 ----
document.addEventListener('change', function (e) {
    const input = e.target;
    if (!input || input.type !== 'file' || input.name !== 'audio_file') return;
    const root = recRoot(input);
    if (!input.files || !input.files.length) return;

    const file = input.files[0];
    const maxBytes = 20 * 1024 * 1024;
    if (file.size > maxBytes) {
        recSay(root, '「' + file.name + '」有 ' + Math.round(file.size / 1048576) +
               ' MB，超过 20 MB 上限，请换小一点的文件。', 'bad');
        try { input.value = ''; } catch (err) { /* 忽略 */ }
        recClearPreview(root);
        return;
    }
    const st = recState(root);
    st.lastFile = file;
    recShowPreview(root, file);
    recSay(root, '已选择文件：' + file.name, 'ok');
    const timer = root.querySelector('.record-timer');
    if (timer) { timer.textContent = '00:00'; timer.classList.remove('is-on', 'is-done'); }
    root.dispatchEvent(new CustomEvent('dialect:audiochange', {
        bubbles: true, detail: { file: file, source: 'file' }
    }));
});

// ---- 离开页面 / 切到后台时把麦克风放掉，别让系统一直显示"正在录音" ----
window.addEventListener('pagehide', function () {
    document.querySelectorAll('.record-area').forEach(function (el) {
        if (recIsRecording(el)) stopRecording(el);
    });
});
document.addEventListener('visibilitychange', function () {
    if (document.visibilityState !== 'hidden') return;
    document.querySelectorAll('.record-area').forEach(function (el) {
        if (recIsRecording(el)) stopRecording(el);
    });
});

// ---- 进页面先体检：这台设备/这个地址能不能录音，提前说清楚 ----
document.addEventListener('DOMContentLoaded', function () {
    const problem = recEnvProblem();
    if (!problem) return;
    document.querySelectorAll('.record-area').forEach(function (area) {
        recSay(area, problem.split('\n')[0], 'bad');
        const btn = area.querySelector('.record-btn');
        if (btn) {
            btn.disabled = true;
            btn.title = problem;
        }
    });
});
