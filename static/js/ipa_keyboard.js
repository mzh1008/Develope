/**
============================================================================
ipa_keyboard.js — 国际音标（IPA）符号输入面板
============================================================================
由于手机上无法直接输入国际音标字符（如 ŋ、ɕ、ʈ、ʔ 等），
我们在页面上做一个可点击的符号面板，用户点击符号后自动填入输入框。

对中文系同学的理解指南：
  国际音标（IPA, International Phonetic Alphabet）包含很多特殊符号，
  这些符号在普通手机键盘上找不到。
  这个面板就像给输入框安装了一个"扩展键盘"，
  把常用的 IPA 符号按类别排列好，点击即可输入。

IPA 符号分类：
  1. 辅音（Consonants）：描述发音部位的符号
  2. 元音（Vowels）：描述口腔开合和舌位的符号
  3. 声调（Tones）：用数字或符号标记声调高低
  4. 变音符号（Diacritics）：附加在字母上的小符号
*/

/**
 * 显示或隐藏 IPA 键盘面板
 *
 * 页面中可能有多处需要 IPA 键盘（搜索页、采集页等），
 * 每次调用这个函数时，会在页面上找到第一个隐藏的 IPA 键盘面板并显示它。
 * 如果面板已经显示，则隐藏它（toggle 切换逻辑）。
 */
function toggleIpaKeyboard() {
    const keyboards = document.querySelectorAll('.ipa-keyboard');

    // 找到第一个 IPA 键盘面板
    for (const kb of keyboards) {
        if (kb.style.display === 'none' || kb.style.display === '') {
            // 显示面板并渲染 IPA 按键
            kb.style.display = 'block';
            renderIpaKeyboard(kb);
            return;
        }
    }

    // 如果所有面板都显示了，隐藏第一个
    if (keyboards.length > 0 && keyboards[0].style.display === 'block') {
        keyboards[0].style.display = 'none';
    }
}

/**
 * 渲染 IPA 键盘内容
 *
 * 把 IPA 符号按类别分组，生成可点击的按钮。
 * 每个按钮点击后会在对应的输入框中插入该符号。
 *
 * @param {HTMLElement} container - 要渲染到的 DOM 容器
 */
function renderIpaKeyboard(container) {
    // 如果已经渲染过了，不再重复渲染
    if (container.querySelector('.ipa-keys')) {
        return;
    }

    // IPA 符号分组定义
    // 每组有一个标题（label）和一组符号（symbols）
    const groups = [
        {
            label: '常用辅音',
            symbols: ['p', 'pʰ', 'b', 't', 'tʰ', 'd', 'k', 'kʰ', 'g', 'ʔ',
                      'm', 'n', 'ŋ', 'ɲ',
                      'f', 'v', 's', 'z', 'ʃ', 'ʒ', 'ɕ', 'ʑ', 'ʂ', 'ʐ', 'x', 'ɣ', 'h', 'ɦ',
                      'ts', 'tsʰ', 'tʃ', 'tʃʰ', 'tɕ', 'tɕʰ',
                      'l', 'ɭ', 'r', 'ɹ', 'j', 'w', 'ʋ']
        },
        {
            label: '常用元音',
            symbols: ['i', 'y', 'ɨ', 'ʉ', 'ɯ', 'u',
                      'ɪ', 'ʏ', 'ʊ',
                      'e', 'ø', 'ɘ', 'ɵ', 'ɤ', 'o',
                      'ɛ', 'œ', 'ɜ', 'ɞ', 'ʌ', 'ɔ',
                      'æ', 'a', 'ɶ', 'ɑ', 'ɒ',
                      'ə', 'ɚ', 'ɝ']
        },
        {
            label: '声调（数字标调法）',
            symbols: ['⁵⁵', '⁴⁴', '³³', '²²', '¹¹',
                      '⁵¹', '⁴²', '³¹', '²¹',
                      '¹⁵', '²⁴', '³⁵', '⁴⁵',
                      '²¹⁴', '²¹³', '²¹²',
                      '¹³', '²⁴', '³⁵']
        },
        {
            label: '变音符号',
            symbols: ['ʰ', 'ʷ', 'ʲ', 'ˠ', 'ˤ', 'ⁿ', 'ˡ',
                      '̃', '̥', '̬', '̤', '̰',
                      '̘', '̙', '̪', '̺', '̻',
                      'ː', 'ˑ', '̆',
                      'ˈ', 'ˌ', '.', '|', '‖']
        },
        {
            label: '其他符号',
            symbols: ['◌', '∅', '~', '>', '<', '+', '-', '=',
                      '(', ')', '[', ']', '/', '\\']
        }
    ];

    // 构建 HTML
    let html = '';
    groups.forEach(function (group) {
        html += '<div class="ipa-section-title">' + group.label + '</div>';
        html += '<div class="ipa-keys">';
        group.symbols.forEach(function (symbol) {
            // onclick 调用 insertIpaSymbol 函数，把符号插入输入框
            // escapeHtml 防止特殊字符破坏 HTML 结构（如 & 需要写成 &amp;）
            html += '<span class="ipa-key" onclick="insertIpaSymbol(\'' +
                    escapeHtml(symbol) + '\')" title="' +
                    escapeHtml(symbol) + '">' +
                    escapeHtml(symbol) + '</span>';
        });
        html += '</div>';
    });

    container.innerHTML = html;
}

/**
 * 把 IPA 符号插入到输入框中
 *
 * 查找页面中所有可见的 IPA 相关输入框（搜索页的 #ipaKeyword 或
 * 采集页的 #ipaInput），在光标位置插入符号。
 *
 * @param {string} symbol - 要插入的 IPA 符号
 */
function insertIpaSymbol(symbol) {
    // 尝试找到页面上当前可见的 IPA 输入框
    const inputs = document.querySelectorAll('#ipaKeyword, #ipaInput');

    for (const input of inputs) {
        // 找到可见的输入框（没有被隐藏的）
        if (input.offsetParent !== null || input === document.activeElement) {
            // 在光标位置插入符号
            const start = input.selectionStart || 0;
            const end = input.selectionEnd || 0;
            const before = input.value.substring(0, start);
            const after = input.value.substring(end);
            input.value = before + symbol + after;

            // 把光标移到插入符号的后面
            const newPos = start + symbol.length;
            input.setSelectionRange(newPos, newPos);

            // 让输入框获得焦点
            input.focus();
            return;
        }
    }

    // 如果没找到可见的 IPA 输入框，尝试插入到当前获得焦点的输入框
    const activeEl = document.activeElement;
    if (activeEl && (activeEl.tagName === 'INPUT' || activeEl.tagName === 'TEXTAREA')) {
        const start = activeEl.selectionStart || 0;
        const end = activeEl.selectionEnd || 0;
        const before = activeEl.value.substring(0, start);
        const after = activeEl.value.substring(end);
        activeEl.value = before + symbol + after;
        const newPos = start + symbol.length;
        activeEl.setSelectionRange(newPos, newPos);
    }
}

/**
 * 对 HTML 敏感字符进行转义
 *
 * 安全原理（重要！）：
 *   如果用户输入的符号中包含 & 或 < 或 > 等特殊字符，
 *   直接拼接到 HTML 中可能破坏页面结构，甚至导致 XSS 攻击
 *   （Cross-Site Scripting，跨站脚本攻击）。
 *
 *   比如：用户在页面上输入 <script>alert('hack')</script>，
 *   如果没有转义，这段代码会被浏览器当成 JavaScript 执行，
 *   黑客就可以窃取用户的登录信息。
 *
 *   转义后，< 变成 &lt;，浏览器就会把它当普通文字显示，
 *   而不是当代码执行。
 *
 * @param {string} text - 需要转义的文本
 * @returns {string} 转义后的安全文本
 */
function escapeHtml(text) {
    const map = {
        '&': '&amp;',   // & 必须最先替换，否则会把其他转义字符中的 & 也替换掉
        '<': '&lt;',
        '>': '&gt;',
        '"': '&quot;',
        "'": '&#039;'
    };
    return text.replace(/[&<>"']/g, function (char) {
        return map[char];
    });
}
