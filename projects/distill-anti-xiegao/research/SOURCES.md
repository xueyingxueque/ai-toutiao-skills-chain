# 调研来源记录（洗稿问题最新解决方案）

> 调研时间：2026-08-17。网络搜索获取，全部来源 URL 留档。

## 一、平台治理与定义类
1. 李镇西《什么是引用、抄袭和洗稿？》— 头条号 https://www.toutiao.com/a7668001417554084415
   - 洗稿定义、三大手法（文字替换/结构重组/元素替换）、雷同比例法律参考
2. 微信整治自媒体乱象（2026-01）— 同花顺转载 https://m.10jqka.com.cn/20260117/c674097122.shtml
   - 2025年12月数据：处理违规原创35877篇、删除抄袭洗稿1032篇、封禁2119个侵权账号
3. 斩断AI洗稿黑灰产业链（2026-07）— 江西评论 https://jxcomment.jxnews.com.cn/system/2026/07/20/031193762.shtml
   - AI洗稿"改写—分发—骗补"产业链、平台/监管/行业三方治理建议
4. 斩断"AI洗稿"产业链，毒流量要有"法"办（2026-07）— 川观新闻 https://www.toutiao.com/article/7664865412969939498/
   - 上海虹口 AI洗稿诈骗案：1.8万补贴、1099账号、诈骗罪判刑
5. 自媒体博主多次被洗稿无奈投诉（剑网2018）— http://ggtui.com.cn/news/273676.html
   - 微信/头条/百家号平台界定标准、新《著作权法》给洗稿戴"紧箍"

## 二、法律与判例类
6. 萬物皆可AI生成，法律如何界定抄襲侵權 — 中新网 https://m.chinanews.com/wap/detail/cht/zw/10443020.shtml
   - 实质性相似标准、整体比对法 vs 抽象过滤比较法、锦绣未央案（判赔74万）
7. 创作雷同算不算侵权？— 合肥律师 https://www.hefeilaws.com/hf/1825741.html
   - 思想与表达二分法、"接触+实质性相似"原则、音乐作品案例
8. 李健莫文蔚歌曲侵权案 — https://m.voc.com.cn/portal/news/show?id=33017440
   - 《错位时空》洗稿案判赔5万、编曲独创性突破
9. 接触+实质性相似+拒不举证+惩罚性赔偿1500万（软件著作权）— https://www.hangzhiqiao.com/article/2004
   - 最高法裁判要点
10. 黑龙江高院知识产权典型案例 — https://www.ciplawyer.cn/articles/158897.html
    - 洗稿（段落删减+文字替换）构成实质性相似判例、短视频文案保护

## 三、技术与工具类
11. Originality.AI Review 2026 — https://ciroapp.com/software/originality-ai
    - 三合一：AI检测+查重+事实核查；定价；付费流程
12. Originality.ai 实测评估 2026 — https://digitalbydefault.ai/blog/originality-ai-content-detection-review-2026
    - 88%检测率、8%误报率；大幅人工编辑后逃逸；"检测分数只是数据点"
13. 查重软件排行榜 2026 — https://wifitalents.com/best/checking-plagiarism-software/ & https://zipdo.co/best/checking-plagiarism-software
    - iThenticate/Copyleaks/Copyscape/Quetext/Plagium 等横向
14. AI检测工具 2025 实战指南（中文）— https://intelliparadigm.com/article/weixin_30985047/2116345
    - 三剑客：Originality.ai（混合模型92%）、GPTZero（溯源分析）、Writer.com；检测使用注意
15. AI内容检测市场格局 2026 — https://pmarketresearch.com/worldwide-plagiarism-checkers-for-chatbots-market-research/
    - Turnitin 2026更新（提升召回+低误报）、检测绕过工具军备竞赛
16. 五大ChatGPT检测器 — https://kingy.ai/blog/the-five-best-chat-gpt-detectors-2025-why-they-matter-and-how-they-stack-up
    - 建议流程 REE（Review-Edit-Evaluate）
17. 人工智能是如何查重的 — https://docs.pingcode.com/insights/gw5o672y55zfas1b4bzzg1cy
    - SimHash/MinHash/embedding 语义检索/混合策略/引用豁免机制
18. AI查重系统高效实现（工程实践）— https://blog.csdn.net/2600_94960128/article/details/157009087
    - 分级过滤（SimHash→语义）、jieba分词、GPU加速、误伤避坑
19. Python SimHash 安全分析 — https://tsight.io/articles/18553278
    - 分词绕过攻击、MD5碰撞、优化建议
20. OpenClaw 多Agent SEO查重改写 — https://intelliparadigm.com/article/weixin_29057163/2173874
    - 三层检测：字面匹配/语义分析/结构特征，漏检率<5%
21. ICML 2025 E2E-LLM-Watermark — https://www.zingnex.cn/forum/thread/icml-2025-e2e-llm-watermark-logits
    - 端到端logits水印框架
22. 文本水印与版权溯源（知识树）— https://hub.baai.org.cn/knowledge-tree/c51876f3-207c-488a-a653-85683466e0e9
    - 水印发展史：KGW绿红名单→语义水印→无偏水印→SynthID-Text→E2E
23. 动态双层隐匿水印专利 — https://d.wanfangdata.com.cn/patent/ZL_CN202511265350.5_CN121167755B_20260616
    - 语义指纹+零宽字符双嵌入+对抗训练
24. MiZero 零水印（风格版权）— https://openreview.net/forum?id=BkB7tDUOFi
25. SAEMARK NeurIPS 2025 — https://blog.csdn.net/c_cpp_csharp/article/details/156907506
    - 黑盒多比特水印，稀疏自编码器
