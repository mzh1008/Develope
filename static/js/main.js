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
// MediaRecorder 是浏览器内置的录音 API。
// 它调用手机/电脑的麦克风进行录音，不需要安装任何插件。

let mediaRecorder = null;   // MediaRecorder 实例
let audioChunks = [];       // 存储录音数据片段
let recordingTimer = null;  // 录音计时器

/**
 * 开始录音
 *
 * 工作原理：
 * 1. 请求用户的麦克风权限（navigator.mediaDevices.getUserMedia）
 * 2. 创建 MediaRecorder 实例
 * 3. 监听 dataavailable 事件，收集音频数据
 * 4. 监听 stop 事件，把音频片段合并为完整的文件
 */
async function startRecording(container) {
    // container：录音区所在元素（多音字页面有多个录音区时，各自独立）。
    // 找不到时回退到全局 document（兼容单录音区页面）。
    const root = container || document;
    try {
        // getUserMedia 是浏览器提供的 API，用于请求麦克风/摄像头权限
        // await 关键字：等待 Promise 完成（类似于在餐厅点餐后等餐）
        // audio: true 表示只要音频，不要视频
        const stream = await navigator.mediaDevices.getUserMedia({ audio: true });

        // 创建录音器
        // mimeType 指定音频格式，优先用 webm（兼容性好），其次用 mp4
        let mimeType = 'audio/webm';
        if (!MediaRecorder.isTypeSupported(mimeType)) {
            mimeType = 'audio/mp4';
        }

        mediaRecorder = new MediaRecorder(stream, { mimeType: mimeType });
        audioChunks = [];

        // dataavailable 事件：录音器收集到一段音频数据时触发
        // 频率取决于 timeslice 参数（在 start 方法中设置）
        mediaRecorder.addEventListener('dataavailable', function (event) {
            if (event.data.size > 0) {
                audioChunks.push(event.data);
            }
        });

        // stop 事件：录音停止时触发
        mediaRecorder.addEventListener('stop', function () {
            // 把所有音频片段合并为一个 Blob（Binary Large Object，二进制大对象）
            // 可以理解为"把碎纸片拼回完整的一页"
            const audioBlob = new Blob(audioChunks, { type: mimeType });

            // 创建一个隐藏的文件输入框，把录音放进去，让表单能提交它
            const file = new File([audioBlob], 'recording.' + (mimeType.includes('webm') ? 'webm' : 'm4a'), {
                type: mimeType
            });

            // DataTransfer 是一个"数据中转站"，用来模拟文件拖放操作
            const dataTransfer = new DataTransfer();
            dataTransfer.items.add(file);

            // 找到录音区所在表单里的文件上传输入框，把录音文件放进去
            const fileInput = root.querySelector('input[type="file"][name="audio_file"]');
            if (fileInput) {
                fileInput.files = dataTransfer.files;
            }
        });

        // 开始录音，每 1000 毫秒（1秒）收集一次数据
        mediaRecorder.start(1000);

        // 更新 UI：录音按钮变红
        const recBtn = root.querySelector('.record-btn') || document.getElementById('recordBtn');
        if (recBtn) {
            recBtn.textContent = '停止录音';
            recBtn.classList.add('recording');
        }

        // 显示录音计时器
        let seconds = 0;
        recordingTimer = setInterval(function () {
            seconds++;
            const timerDisplay = root.querySelector('.record-timer') || document.getElementById('recordTimer');
            if (timerDisplay) {
                const mins = Math.floor(seconds / 60);
                const secs = seconds % 60;
                timerDisplay.textContent =
                    String(mins).padStart(2, '0') + ':' + String(secs).padStart(2, '0');
            }
        }, 1000);

    } catch (error) {
        // 用户拒绝了麦克风权限，或者设备没有麦克风
        alert('无法访问麦克风。请确保：\n1. 已授予麦克风权限\n2. 设备有麦克风\n错误信息：' + error.message);
        console.error('录音错误：', error);
    }
}

/**
 * 停止录音
 */
function stopRecording(container) {
    const root = container || document;

    if (mediaRecorder && mediaRecorder.state === 'recording') {
        mediaRecorder.stop();

        // 停止麦克风流（释放资源，否则浏览器会一直显示"正在录音"的指示器）
        mediaRecorder.stream.getTracks().forEach(function (track) {
            track.stop();
        });
    }

    // 停止计时器
    if (recordingTimer) {
        clearInterval(recordingTimer);
        recordingTimer = null;
    }

    // 恢复按钮状态
    const recBtn = root.querySelector('.record-btn') || document.getElementById('recordBtn');
    if (recBtn) {
        recBtn.textContent = '开始录音';
        recBtn.classList.remove('recording');
    }
}

/**
 * 切换录音状态（开始/停止）
 * 绑定到录音按钮的 onclick 事件；通过 event 找到所在录音区，
 * 支持同一页面多个录音区（多音字场景）互不干扰。
 */
function toggleRecording(event) {
    // 找到被点击按钮所在的录音面板（多音字页面每个字一个面板）
    let container = null;
    if (event && event.currentTarget) {
        container = event.currentTarget.closest('.search-panel') ||
                     event.currentTarget.closest('form');
    }
    if (mediaRecorder && mediaRecorder.state === 'recording') {
        stopRecording(container);
    } else {
        startRecording(container);
    }
}
