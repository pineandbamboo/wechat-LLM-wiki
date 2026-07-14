---
type: engineering-report
---
# Linker 遵循率探针报告 · 2026-07-14

- 模型：`deepseek-v4-pro` @ https://api.deepseek.com
- 词表规模：66 页；探针：20 条；轮数：3（成功 1）

## 汇总

| run | accuracy | slug 圈内率 | schema 合法率 | 分桶(correct/total) |
| --- | --- | --- | --- | --- |
| 1 | 100% | 100% | 100% | {'exact': '5/5', 'cross-lang': '5/5', 'synonym': '4/4', 'new': '3/3', 'discard': '3/3'} |
| 2 | — | — | — | ERROR: JSONDecodeError: Expecting value: line 1 column 1 (char 0) |
| 3 | — | — | — | ERROR: JSONDecodeError: Expecting property name enclosed in double quotes: line 4 column 1 (char 26) |

## 逐条明细（最后一轮成功运行）

| mention | 预期 | 实得 | slug | 判定 |
| --- | --- | --- | --- | --- |
| 通货膨胀 | existing | existing | tong-huo-peng-zhang | ✓ |
| 储蓄 | existing | existing | chu-xu | ✓ |
| 道德风险 | existing | existing | moral-hazard | ✓ |
| 量化宽松 | existing | existing | liang-hua-kuan-song | ✓ |
| 通货紧缩 | existing | existing | tong-huo-jin-suo | ✓ |
| Austrian School of Economics | existing | existing | austrian-economics | ✓ |
| 凯恩斯主义经济学 | existing | existing | kai-en-si-zhu-yi | ✓ |
| Inflation | existing | existing | tong-huo-peng-zhang | ✓ |
| 法定货币 | existing | existing | fiat-money | ✓ |
| 金本位制 | existing | existing | gold-standard | ✓ |
| QE 政策 | existing | existing | liang-hua-kuan-song | ✓ |
| 生产率 | existing | existing | sheng-chan-li | ✓ |
| 储蓄向投资的转化 | existing | existing | chu-xu-yu-tou-zi | ✓ |
| 银行的中介职能 | existing | existing | yin-xing-zhong-jie | ✓ |
| 比特币 | new | new |  | ✓ |
| 现代货币理论（MMT） | new | new |  | ✓ |
| 庞氏骗局 | new | new |  | ✓ |
| 艾伯徒手抓鱼的效率困境 | discard | discard |  | ✓ |
| 美元霸权终将崩溃 | discard | discard |  | ✓ |
| 小岛居民投票决定修建灯塔 | discard | discard |  | ✓ |

## 结论判据（docs/DIGEST_LAYER_REDESIGN.md §6-风险1）

- slug 圈内率 ≥90% 且 accuracy ≥80% → P-D3.1 采用单次 link 调用 + validator 兜底。
- 70%~90% → 加失败重试与降级链（选择不在清单 → 降级 NEW → near-dup 检查）。
- <70% → 强确定性预筛，模型只做逐条 是/否 确认式对齐。
