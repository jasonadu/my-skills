# 问题排查与可复用经验（双语阅读）

来源：SOP「问题与优化建议」。构建过程中按本表排查，避免重复踩坑。

## 1. 常见问题与解决

| 问题 | 原因 | 解决办法 |
|---|---|---|
| 列表项中文无浅蓝背景 | 最初只给 `p.zh` 写了样式，漏了 `li .zh` | 补 `li .zh` 与 `p.zh` 同规格样式（book_theme.py 已内置） |
| f-string 里 `P('en','zh')` 被当字面文本输出 | f-string 内函数调用未求值 | 必须写成 `{P('en','zh')}`；用 `scripts/fix_braces.py` 批量补花括号 |
| 批量补 `}` 误加到末尾 `page()` 行 | 后处理脚本不分上下文 | fix_braces.py 只处理以 `P(`/`LI(` 开头的行，不碰 `page(`/`img_b64(`；仍出错时手动删除该行尾多余的 `}` |
| `SyntaxError: expressions nested too deeply` | 代码块里的 JSON `{}` 与 f-string 冲突 | 代码块抽成普通字符串变量（`CODE_X = '''...'''`），用 `+ CODE_X` 拼接，不写进 f-string |
| `{<P(` 误写（后处理把 `{` 加在 `<P` 前） | 模板拼接行首是 `<P(...)` | `sed 's/{<P(/{P(/g'` 修正 |
| jpx(JPEG2000) 图浏览器不显示 | PDF 内嵌 JPEG2000 未转码 | PIL 统一转 RGB/JPEG（extract_assets.py 已内置） |
| 图过大导致 HTML 膨胀 | 原图 MB 级 | 宽限 800px、JPEG q≈68，单图压到 30~80KB |
| **中英对照模式下译文整页不显示**（实测 98 段中文只显示 0 段，切换模式像「对照显示坏了」） | 模板把 `p.zh` / `li .zh` 写成 `display:none`，全靠点击英文段加 `.show` 才出现——首屏等于「只有英文」 | 可见性语义反转：对照模式 `body[data-mode="both"] p.zh, body[data-mode="both"] li .zh{display:block}` 默认全显示，点击改成加 `.hide` 临时隐藏 |
| 反转后点击仍隐不掉中文 | `.zh.hide{display:none}` 权重 (0,2,0)，压不住 `body[data-mode="both"] p.zh` (0,2,2)，规则被覆盖 | 隐藏规则必须带同名前缀：`body[data-mode="both"] .zh.hide{display:none}`（0,3,0）；任何「新加规则改不动既有样式」先算两边权重 |
| 仅英文模式标题/图注旁的中文小字还在 | `.zh-inline` 不属于 `.zh`，`body[data-mode="en"] .zh{display:none}` 匹配不到 | 补 `body[data-mode="en"] .zh-inline{display:none !important}` |
| 列表项中文点了没反应 | 点击事件写死 `closest('p.en')`，而 `LI()` 生成的是 `li` 内的 `span.en`，向上找不到 `p.en` | 选择器改为 `closest('p.en, span.en')`；新增元素类型时同步核对事件委托选择器 |
| 仅英文模式下点英文段调不出译文 | en 模式的隐藏规则是 `display:none !important`，普通 `.zh.show{display:block}` 无 `!important`，直接作废 | 覆盖 `!important` 必须同样 `!important` 且权重更高：`body[data-mode="en"] .zh.show{display:block !important}`（0,3,0 > 0,2,1） |
| 点击类名语义随模式漂移，代码越写越乱 | 同一元素要两种反向操作（en 模式调出 / other 模式隐藏） | 点击处理里按当前 `mode` 选类名：`var cls = (mode==='en') ? 'show' : 'hide'`，两个状态互不干扰、切模式不串味 |

## 2. 可复用经验

1. **先样板后批量**：先做 1 章给用户验收样式，再沉淀共享模板，避免全书返工。
2. **模板与内容分离**：`book_theme.py` 一处改、全局生效；新增章只写正文。
3. **代码块不入 f-string**：含花括号的代码一律抽成独立字符串变量，避免转义地狱。
4. **图先压后嵌**：base64 内嵌前必须压缩，否则单章 HTML 会冲到数 MB。
5. **书签页码与物理页常有偏移**：页范围换算以 PDF 书签（`get_toc()`）为准。
6. **可见性默认值走「默认显示 + `.hide` 临时隐藏」，别用「默认隐藏 + `.show` 点击展开」**：
   后者一旦模板/脚本没触发点击，整页就是残废状态，而且用户看到的是「功能坏了」而非「要再点一下」。
   只有在「默认必须隐藏」的模式里（如仅英文模式的译文「偷看」）才用 `.show`，并且要配一条
   `!important` + 更高权重的覆盖规则，否则被该模式的隐藏规则吃掉。
7. **改样式前先算选择器权重**，特别是模板里已有 `body[data-mode=…] X` 这类带属性选择器的规则；
   新增一条「看起来对」的规则可能完全被覆盖，浏览器实测比读 CSS 可靠。
8. **三态模式改动后必跑无头实测**：用 chromium 读 `getComputedStyle` 逐模式核对
   `p.zh / li .zh / .zh-inline / p.en` 的 display，并验证点击一次、点击两次的往返。

## 3. 后续可选优化方向

- 构建脚本参数化：把「页范围 + 图号映射」做成配置表，减少每章重复代码。
- 加 `build_all.py` 一键顺序构建全部章节。
- 翻译精度：当前为压缩式意译（部分章节把清单类内容合并为要点），
  若需逐句严格对应可再做精修。
- 可加搜索/全文索引（如 Pagefind）支持多章规模的内容检索。
- 若推荐书目按约定跳过，如需补全可另加 `other-books.html`。
