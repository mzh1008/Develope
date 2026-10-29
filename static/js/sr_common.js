/**
 * =============================================================================
 * sr_common.js — 搜索结果页 / 词条详情页 共用的交互脚本
 * =============================================================================
 * 两个页面渲染同一套「方言点分组 + 读音记录 + 精简播放器」 markup
 * （见 templates/_search_result_groups.html），所以交互也抽到这里共用：
 *   · toggleSrGroup   方言点分组条：展开 / 收起该点的读音记录
 *   · togglePassage   长篇语料：展开 / 收起正文
 *   · 精简播放器      把原生 <audio> 藏起来，用设计稿的小播放条做界面
 * 同时只允许一个音频出声（base.html 里的全局 play 监听会暂停其它音频）。
 * =============================================================================
 */

/** 方言点分组条：点标题展开 / 收起该方言点的读音记录 */
function toggleSrGroup(btn) {
    var body = btn.nextElementSibling;
    if (!body) return;
    var open = btn.getAttribute('aria-expanded') === 'true';
    btn.setAttribute('aria-expanded', open ? 'false' : 'true');
    body.hidden = open;
}

/** 长篇语料：展开 / 收起正文 */
function togglePassage(btn) {
    var target = document.getElementById(btn.getAttribute('data-target'));
    if (!target) return;
    var open = !target.hidden;
    target.hidden = open;
    btn.innerHTML = open ? '展开<br>内容' : '收起<br>内容';
}

document.addEventListener('DOMContentLoaded', function () {
    document.querySelectorAll('.sr-player').forEach(function (player) {
        var audio = player.querySelector('audio');
        var btn = player.querySelector('.sr-play');
        var time = player.querySelector('.sr-time');
        var track = player.querySelector('.sr-track');
        var fill = player.querySelector('.sr-fill');
        if (!audio || !btn) return;

        function mmss(sec) {
            if (!isFinite(sec) || sec < 0) sec = 0;
            var m = Math.floor(sec / 60);
            var s = Math.floor(sec % 60);
            return m + ':' + (s < 10 ? '0' + s : s);
        }

        function render() {
            time.textContent = mmss(audio.currentTime) + '/' + mmss(audio.duration);
            fill.style.width = (audio.duration ? (audio.currentTime / audio.duration * 100) : 0) + '%';
        }

        btn.addEventListener('click', function () {
            if (audio.paused) { audio.play(); } else { audio.pause(); }
        });
        audio.addEventListener('play', function () { player.classList.add('is-playing'); });
        audio.addEventListener('pause', function () { player.classList.remove('is-playing'); });
        audio.addEventListener('ended', function () {
            player.classList.remove('is-playing');
            render();
        });
        audio.addEventListener('timeupdate', render);
        audio.addEventListener('loadedmetadata', render);
        track.addEventListener('click', function (event) {
            if (!audio.duration) return;
            var rect = track.getBoundingClientRect();
            audio.currentTime = (event.clientX - rect.left) / rect.width * audio.duration;
            render();
        });
        render();
    });
});
