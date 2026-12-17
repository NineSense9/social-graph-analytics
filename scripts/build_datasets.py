#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
面向社交网络的图数据管理与分析系统 — 预置数据集与异常注入基准构建脚本

仅依赖 Python 3 标准库，零第三方依赖即可直接运行：
    python scripts/build_datasets.py

生成三套严格符合 docs/api_contract.md 规范的预置数据集：
1. data/presets/campus_social_clean/ : 300 节点中文校园纯净社交网络（无异常基线）
2. data/presets/campus_social/       : 318 节点中文校园社交网络（含 PyGOD/BOND 三模式 18 个预注入异常）
3. data/presets/snap_facebook/       : 1050 节点真实社交拓扑基准测试集（SNAP Facebook 采样 / Holme-Kim 回退 + 50 个异常）
"""

from __future__ import annotations

import csv
import gzip
import heapq
import json
import math
import random
import ssl
import urllib.error
import urllib.request
from collections import Counter, defaultdict, deque
from datetime import date, timedelta
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Set, Tuple

ROOT_DIR = Path(__file__).resolve().parent.parent
PRESETS_DIR = ROOT_DIR / "data" / "presets"
UPLOADS_GITKEEP = ROOT_DIR / "data" / "uploads" / ".gitkeep"

SNAP_FB_URL = "https://snap.stanford.edu/data/facebook_combined.txt.gz"

USER_COLUMNS = [
    "id",
    "username",
    "nickname",
    "department",
    "bio",
    "account_age_days",
    "post_count",
    "is_anomaly",
    "anomaly_type",
]

EDGE_COLUMNS = [
    "source",
    "target",
    "relation_type",
    "weight",
    "created_at",
]

CAMPUS_DEPARTMENTS: List[Tuple[str, int]] = [
    ("计算机学院", 56),
    ("人工智能学院", 52),
    ("电子信息学院", 50),
    ("经济管理学院", 48),
    ("数学与统计学院", 48),
    ("数字媒体学院", 46),
]

DEPT_BIOS: Dict[str, List[str]] = {
    "计算机学院": [
        "图数据库与分布式系统爱好者，常驻系统实验室",
        "开源社区贡献者 / Rust & Python 后端开发",
        "ACM 算法竞赛队成员，热爱图论与数据结构",
        "操作系统与编译原理助教，欢迎技术交流",
        "云原生与微服务实践者，周末约羽毛球",
        "全栈 Web 开发者，正在维护校园开源工具",
        "数据库内核方向本科生，日常刷论文与写代码",
        "网络安全与密码学兴趣小组，CTF 选手",
    ],
    "人工智能学院": [
        "图神经网络与异常检测研究，PyG 重度用户",
        "大模型智能体与知识图谱推理方向",
        "多模态学习与视觉表征实验室，日常炼丹",
        "强化学习与决策优化，喜欢科幻与夜跑",
        "自然语言处理与信息抽取，长期寻找合作者",
        "机器学习理论与可解释性研究，咖啡续命",
        "联邦学习与数据隐私保护，欢迎跨院交流",
        "具身智能与机器人感知方向，热爱摄影",
    ],
    "电子信息学院": [
        "嵌入式系统与 FPGA 开发，全国电赛队员",
        "无线通信与信号处理方向，业余无线电爱好者",
        "校机器人战队硬件组，专注高速 PCB 与电控",
        "物联网传感网络与边缘智能计算",
        "数字集成电路设计入门，常驻图书馆四楼",
        "光电检测与智能硬件创客，喜欢动手造轮子",
        "雷达信号处理与阵列天线仿真，羽毛球社成员",
        "自动控制与无人机飞控算法调优",
    ],
    "经济管理学院": [
        "金融科技与量化数据分析，关注社交网络经济",
        "市场营销与消费者行为研究，校辩论队成员",
        "商业数据分析与数字化运营，Python 可视化玩家",
        "供应链优化与运筹决策，喜欢慢跑与读书",
        "大学生创业中心项目负责人，寻找技术合伙人",
        "行为金融与风险管理研究，桌游社常客",
        "平台经济与网络效应案例分析，爱好旅行",
        "会计信息系统与企业数字化转型关注者",
    ],
    "数学与统计学院": [
        "复杂网络统计建模与随机过程方向",
        "应用统计与贝叶斯推断，R / Python 双修",
        "组合数学与谱图理论迷，数学建模国赛队员",
        "金融统计与高维异常点检测理论研究",
        "最优化方法与数值线性代数，安静推公式",
        "概率论与马氏链蒙特卡洛模拟，围棋爱好者",
        "生物统计与因果推断研习中，喜欢古典乐",
        "拓扑数据分析与流形学习探索",
    ],
    "数字媒体学院": [
        "信息可视化与交互设计，D3 / WebGL 创作者",
        "独立游戏策划与开发，Unity & Blender 日常",
        "动态图形设计与前端视觉体验研究",
        "校园纪录片摄影师，新媒体中心主创",
        "AIGC 视觉艺术与创意编程，喜欢看展与插画",
        "三维角色建模与次世代渲染，动漫社成员",
        "人机交互与用户体验评估，关注无障碍设计",
        "数字音频处理与交互装置艺术设计",
    ],
}

FB_COMMUNITIES: List[str] = [
    "社群A·理工校友圈",
    "社群B·开源技术圈",
    "社群C·学术科研圈",
    "社群D·数字创意圈",
    "社群E·金融创投圈",
    "社群F·户外运动圈",
    "社群G·音乐影像圈",
    "社群H·游戏电竞圈",
]

FB_BIOS: Dict[str, List[str]] = {
    "社群A·理工校友圈": ["计算机与工程院系校友交流", "软件架构师，关注图计算与大数据", "硅谷/海淀工程师日常分享"],
    "社群B·开源技术圈": ["开源项目维护者，热爱分布式与图分析", "全栈开发与云原生技术探讨", "Linux 与高性能网络编程"],
    "社群C·学术科研圈": ["复杂网络与数据挖掘方向研究者", "机器学习顶会论文阅读小组", "跨学科计算社会学探索"],
    "社群D·数字创意圈": ["交互视觉与数据艺术创作者", "UI/UX 设计师，分享作品与灵感", "独立数字媒体工作室主理人"],
    "社群E·金融创投圈": ["科技行业二级市场与量化研究", "早期硬科技创业与产品增长", "金融风控与反欺诈图谱实践"],
    "社群F·户外运动圈": ["周末徒步越野与马拉松打卡", "骑行俱乐部成员，探索城市周边", "攀岩与露营装备爱好者"],
    "社群G·音乐影像圈": ["独立音乐与黑胶唱片收藏", "街头摄影与人文纪实创作", "电影节志愿者与影评写作者"],
    "社群H·游戏电竞圈": ["策略游戏与独立游戏评测", "高校电竞联谊赛组织者", "游戏数值系统与社交生态观察"],
}

SURNAMES: List[Tuple[str, str]] = [
    ("林", "lin"), ("陈", "chen"), ("张", "zhang"), ("王", "wang"), ("李", "li"),
    ("刘", "liu"), ("赵", "zhao"), ("周", "zhou"), ("吴", "wu"), ("徐", "xu"),
    ("孙", "sun"), ("朱", "zhu"), ("马", "ma"), ("胡", "hu"), ("郭", "guo"),
    ("何", "he"), ("高", "gao"), ("罗", "luo"), ("郑", "zheng"), ("梁", "liang"),
    ("谢", "xie"), ("宋", "song"), ("唐", "tang"), ("许", "xu"), ("韩", "han"),
    ("冯", "feng"), ("邓", "deng"), ("曹", "cao"), ("彭", "peng"), ("曾", "zeng"),
    ("肖", "xiao"), ("田", "tian"), ("董", "dong"), ("袁", "yuan"), ("潘", "pan"),
    ("于", "yu"), ("蒋", "jiang"), ("蔡", "cai"), ("余", "yu"), ("杜", "du"),
    ("叶", "ye"), ("程", "cheng"), ("苏", "su"), ("魏", "wei"), ("吕", "lv"),
    ("丁", "ding"), ("任", "ren"), ("沈", "shen"), ("姚", "yao"), ("卢", "lu"),
    ("傅", "fu"), ("钟", "zhong"), ("姜", "jiang"), ("崔", "cui"), ("谭", "tan"),
    ("陆", "lu"), ("汪", "wang"), ("范", "fan"), ("金", "jin"), ("石", "shi"),
]

GIVEN_CHARS: List[Tuple[str, str]] = [
    ("宇", "yu"), ("晨", "chen"), ("浩", "hao"), ("然", "ran"), ("轩", "xuan"),
    ("博", "bo"), ("泽", "ze"), ("睿", "rui"), ("嘉", "jia"), ("明", "ming"),
    ("哲", "zhe"), ("俊", "jun"), ("杰", "jie"), ("航", "hang"), ("瑞", "rui"),
    ("凯", "kai"), ("铭", "ming"), ("远", "yuan"), ("桐", "tong"), ("欣", "xin"),
    ("怡", "yi"), ("悦", "yue"), ("涵", "han"), ("琪", "qi"), ("瑶", "yao"),
    ("薇", "wei"), ("敏", "min"), ("静", "jing"), ("雯", "wen"), ("琳", "lin"),
    ("雪", "xue"), ("雅", "ya"), ("楠", "nan"), ("思", "si"), ("源", "yuan"),
    ("宁", "ning"), ("畅", "chang"), ("旭", "xu"), ("阳", "yang"), ("帆", "fan"),
    ("辰", "chen"), ("逸", "yi"), ("霖", "lin"), ("瑾", "jin"), ("瑜", "yu"),
    ("清", "qing"), ("妍", "yan"), ("沐", "mu"), ("恒", "heng"), ("澄", "cheng"),
]

# 与 docs/api_contract.md 示例严格对齐的锚点学生姓名
PINNED_CAMPUS_NAMES: Dict[int, Tuple[str, str]] = {
    1: ("林宇", "lin_yu"),
    2: ("陈晨", "chen_chen"),
    3: ("王磊", "wang_lei"),
    10: ("赵敏", "zhao_min"),
    42: ("周杰", "zhou_jie"),
    88: ("吴桐", "wu_tong"),
}


def generate_unique_chinese_identities(
    count: int,
    rng: random.Random,
    pinned: Optional[Dict[int, Tuple[str, str]]] = None,
    username_prefix: str = "",
) -> List[Tuple[str, str]]:
    """生成 count 个不重复的自然中文姓名与拼音 username。"""
    pinned = pinned or {}
    used_nicknames: Set[str] = {nick for nick, _ in pinned.values()}
    used_usernames: Set[str] = {uname for _, uname in pinned.values()}
    results: List[Tuple[str, str]] = []

    for idx in range(1, count + 1):
        if idx in pinned:
            results.append(pinned[idx])
            continue

        while True:
            s_char, s_py = rng.choice(SURNAMES)
            if rng.random() < 0.42:
                g1_char, g1_py = rng.choice(GIVEN_CHARS)
                nickname = f"{s_char}{g1_char}"
                base_uname = f"{s_py}_{g1_py}"
            else:
                g1_char, g1_py = rng.choice(GIVEN_CHARS)
                g2_char, g2_py = rng.choice(GIVEN_CHARS)
                if g1_char == g2_char:
                    continue
                nickname = f"{s_char}{g1_char}{g2_char}"
                base_uname = f"{s_py}_{g1_py}{g2_py}"

            if nickname in used_nicknames:
                continue

            uname = f"{username_prefix}{base_uname}"
            suffix = 2
            while uname in used_usernames:
                uname = f"{username_prefix}{base_uname}{suffix}"
                suffix += 1

            used_nicknames.add(nickname)
            used_usernames.add(uname)
            results.append((nickname, uname))
            break

    return results


def random_date_str(rng: random.Random, max_days_ago: int, min_days_ago: int = 1) -> str:
    anchor = date(2026, 3, 15)
    lo = max(1, min(min_days_ago, max_days_ago))
    hi = max(lo, max_days_ago)
    delta = rng.randint(lo, hi)
    return (anchor - timedelta(days=delta)).isoformat()


# ==============================================================================
# 1. 中文校园纯净社交网络构建 (campus_social_clean: 300 节点)
# ==============================================================================


def build_campus_clean_dataset(seed: int = 20260315) -> Tuple[List[dict], List[dict]]:
    """
    构建 300 名跨院系学生的真实感校园社交网络：
    - 6 个院系社群内部：小世界近邻环（k=2 双向三角闭合）+ 社团/实验室小团组 + 院系活跃骨干优先连接
    - 跨院系：选修课/校级社团弱桥接边（含部分跨院三角闭合）
    - 统计特性：总有向边 ~1550 条，平均局部聚类系数 ~0.40（0.25~0.55），互关率 > 60%
    """
    rng = random.Random(seed)
    identities = generate_unique_chinese_identities(300, rng, pinned=PINNED_CAMPUS_NAMES)

    users: List[dict] = []
    dept_members: Dict[str, List[str]] = defaultdict(list)
    user_map: Dict[str, dict] = {}

    cursor = 0
    for dept_name, dept_size in CAMPUS_DEPARTMENTS:
        bios = DEPT_BIOS[dept_name]
        for local_i in range(dept_size):
            uid = f"U{cursor + 1:04d}"
            nickname, username = identities[cursor]
            age_days = rng.randint(180, 1200)
            # 活跃度采用温和右偏分布，避免极端巨型节点混淆异常边界
            base_posts = int(12 + 165 * (rng.random() ** 1.7))
            post_count = max(10, min(200, base_posts + rng.randint(-4, 10)))
            bio = bios[(local_i + rng.randint(0, 2)) % len(bios)]

            u_obj = {
                "id": uid,
                "username": username,
                "nickname": nickname,
                "department": dept_name,
                "bio": bio,
                "account_age_days": age_days,
                "post_count": post_count,
                "is_anomaly": 0,
                "anomaly_type": "normal",
            }
            users.append(u_obj)
            user_map[uid] = u_obj
            dept_members[dept_name].append(uid)
            cursor += 1

    # 无向关系骨架 + 是否双向互关标记: pair (min_u, max_v) -> mode ("mutual" | "u_to_v" | "v_to_u")
    pair_mode: Dict[Tuple[str, str], str] = {}
    undirected_adj: Dict[str, Set[str]] = defaultdict(set)

    def add_social_pair(u: str, v: str, mutual_prob: float, prefer_target: Optional[str] = None) -> bool:
        if u == v:
            return False
        a, b = (u, v) if u < v else (v, u)
        if (a, b) in pair_mode:
            return False
        if rng.random() < mutual_prob:
            mode = "mutual"
        else:
            target = prefer_target if prefer_target in (u, v) else (v if rng.random() < 0.5 else u)
            mode = "a_to_b" if target == b else "b_to_a"
        pair_mode[(a, b)] = mode
        undirected_adj[u].add(v)
        undirected_adj[v].add(u)
        return True

    # Step A: 各院系内部环形近邻（宿舍/同班同学），形成高聚类三角基座
    dept_hubs: Dict[str, List[str]] = {}
    for dept_name, members in dept_members.items():
        m = len(members)
        # 每个院系选取 4 名活跃学生骨干（学生会/实验室学长），度数适中（无向度上限控制在 ~15）
        hubs = members[:4]
        dept_hubs[dept_name] = hubs

        for i in range(m):
            u = members[i]
            v1 = members[(i + 1) % m]
            v2 = members[(i + 2) % m]
            # 室友/同桌高度双向互关
            add_social_pair(u, v1, mutual_prob=0.82)
            add_social_pair(u, v2, mutual_prob=0.68)

        # Step B: 院系内兴趣小组/课题组三角闭合边（优先连接到邻居的邻居或院内骨干）
        extra_intra_target = int(m * 1.05)
        added = 0
        attempts = 0
        while added < extra_intra_target and attempts < extra_intra_target * 20:
            attempts += 1
            u = rng.choice(members)
            if len(undirected_adj[u]) >= 13:
                continue

            # 72% 概率做二跳朋友三角闭合，28% 概率连接院内活跃骨干/同院同学
            candidates: List[str] = []
            if rng.random() < 0.72 and undirected_adj[u]:
                friend = rng.choice(list(undirected_adj[u]))
                candidates = [
                    w for w in undirected_adj[friend]
                    if w != u and w not in undirected_adj[u] and user_map[w]["department"] == dept_name
                    and len(undirected_adj[w]) < 15
                ]
            if not candidates:
                pool = hubs if rng.random() < 0.45 else members
                candidates = [
                    w for w in pool
                    if w != u and w not in undirected_adj[u] and len(undirected_adj[w]) < 15
                ]
            if not candidates:
                continue

            v = rng.choice(candidates)
            prefer = v if v in hubs else None
            if add_social_pair(u, v, mutual_prob=0.58, prefer_target=prefer):
                added += 1

    # Step C: 跨院系社团/选修课桥接边（少量跨院系弱连接 + 少量社团三角闭合，确保全图强连通）
    dept_names = [d for d, _ in CAMPUS_DEPARTMENTS]
    for idx, d1 in enumerate(dept_names):
        d2 = dept_names[(idx + 1) % len(dept_names)]
        # 相邻院系骨干互通，确保全图高连通
        add_social_pair(dept_hubs[d1][0], dept_hubs[d2][0], mutual_prob=0.85)
        add_social_pair(dept_hubs[d1][1], dept_hubs[d2][2], mutual_prob=0.70)

    cross_pairs_target = 78
    cross_added = 0
    attempts = 0
    while cross_added < cross_pairs_target and attempts < 2000:
        attempts += 1
        d1, d2 = rng.sample(dept_names, 2)
        u = rng.choice(dept_members[d1])
        v = rng.choice(dept_members[d2])
        if len(undirected_adj[u]) >= 15 or len(undirected_adj[v]) >= 15:
            continue
        if add_social_pair(u, v, mutual_prob=0.52):
            cross_added += 1
            # 35% 概率在跨院社团再认识一位同社团朋友，构成自然跨院三角
            if rng.random() < 0.35 and cross_added < cross_pairs_target:
                v_friends = [
                    w for w in undirected_adj[v]
                    if w != u and w not in undirected_adj[u] and len(undirected_adj[w]) < 15
                ]
                if v_friends:
                    w = rng.choice(v_friends)
                    if add_social_pair(u, w, mutual_prob=0.55):
                        cross_added += 1

    # 将 pair_mode 展开为有向 FOLLOWS 边列表
    edges: List[dict] = []
    for (a, b), mode in sorted(pair_mode.items()):
        same_dept = user_map[a]["department"] == user_map[b]["department"]
        max_common_age = min(user_map[a]["account_age_days"], user_map[b]["account_age_days"])
        created_base = random_date_str(rng, max_days_ago=max(30, max_common_age - 5), min_days_ago=15)

        if mode == "mutual":
            w_ab = round(rng.uniform(1.4, 2.8) if same_dept else rng.uniform(1.1, 2.0), 2)
            w_ba = round(rng.uniform(1.4, 2.8) if same_dept else rng.uniform(1.1, 2.0), 2)
            edges.append({
                "source": a,
                "target": b,
                "relation_type": "FOLLOWS",
                "weight": w_ab,
                "created_at": created_base,
            })
            edges.append({
                "source": b,
                "target": a,
                "relation_type": "FOLLOWS",
                "weight": w_ba,
                "created_at": created_base,
            })
        elif mode == "a_to_b":
            w_ab = round(rng.uniform(1.0, 1.9) if same_dept else rng.uniform(0.9, 1.5), 2)
            edges.append({
                "source": a,
                "target": b,
                "relation_type": "FOLLOWS",
                "weight": w_ab,
                "created_at": created_base,
            })
        else:
            w_ba = round(rng.uniform(1.0, 1.9) if same_dept else rng.uniform(0.9, 1.5), 2)
            edges.append({
                "source": b,
                "target": a,
                "relation_type": "FOLLOWS",
                "weight": w_ba,
                "created_at": created_base,
            })

    return users, edges


# ==============================================================================
# 2. PyGOD / NeurIPS 2022 BOND 风格三模式结构异常注入器
# ==============================================================================


def pick_low_overlap_targets(
    normal_ids: List[str],
    undirected_adj: Dict[str, Set[str]],
    k: int,
    rng: random.Random,
    by_dept: Optional[Dict[str, List[str]]] = None,
) -> List[str]:
    """
    跨社群随机抽取 k 个彼此尽量不相邻的正常目标节点，
    模拟盲目跨圈群发/随机抓取，确保局部聚类系数接近 0。
    """
    selected: List[str] = []
    selected_set: Set[str] = set()

    if by_dept:
        dept_keys = list(by_dept.keys())
        rng.shuffle(dept_keys)
        buckets = {d: list(by_dept[d]) for d in dept_keys}
        for d in buckets:
            rng.shuffle(buckets[d])
        pool: List[str] = []
        max_len = max(len(v) for v in buckets.values())
        for i in range(max_len):
            for d in dept_keys:
                if i < len(buckets[d]):
                    pool.append(buckets[d][i])
    else:
        pool = list(normal_ids)
        rng.shuffle(pool)

    # 第一轮严格筛选无内部连边的独立集
    for cand in pool:
        if len(selected) >= k:
            break
        if cand in selected_set:
            continue
        if not (undirected_adj[cand] & selected_set):
            selected.append(cand)
            selected_set.add(cand)

    # 若独立集不足 k，则允许至多 1 条偶发邻居连边补齐
    if len(selected) < k:
        for cand in pool:
            if len(selected) >= k:
                break
            if cand in selected_set:
                continue
            if len(undirected_adj[cand] & selected_set) <= 1:
                selected.append(cand)
                selected_set.add(cand)

    if len(selected) < k:
        for cand in pool:
            if len(selected) >= k:
                break
            if cand not in selected_set:
                selected.append(cand)
                selected_set.add(cand)

    return selected


def inject_three_mode_anomalies(
    clean_users: List[dict],
    clean_edges: List[dict],
    num_spammers: int,
    num_cliques_nodes: int,
    num_random_bots: int,
    id_prefix: str,
    spammer_out_range: Tuple[int, int],
    bot_deg_range: Tuple[int, int],
    seed: int,
) -> Tuple[List[dict], List[dict]]:
    """
    在纯净社交图基础上注入三类典型结构异常（参考 PyGOD / BOND 协议）：
    1. spammer    : 超高单向出度，跨社群随机无三角目标，0~2 个回关，入出度极度失衡。
    2. clique     : 每 6 个账号组成完全双向互关团伙（K_6），并协同向 4 个高热度目标单向刷热度，
                    总有向度 ~14-15（与普通活跃用户接近，使单维度数 Z-Score 难以完美区分，
                    但局部聚类密度 ~0.82、低 PageRank、高邻居平均度及谱嵌入特征极其显著）。
    3. random_bot : 跨所有社群建立中等偏高（无三角闭合）散乱连接，聚类系数接近 0，注册天数极短。
    """
    rng = random.Random(seed)
    users = [dict(u) for u in clean_users]
    edges = [dict(e) for e in clean_edges]

    existing_edges: Set[Tuple[str, str]] = {(e["source"], e["target"]) for e in edges}
    undirected_adj: Dict[str, Set[str]] = defaultdict(set)
    normal_deg: Counter = Counter()
    by_dept: Dict[str, List[str]] = defaultdict(list)

    for u in clean_users:
        by_dept[u["department"]].append(u["id"])
    for e in clean_edges:
        s, t = e["source"], e["target"]
        undirected_adj[s].add(t)
        undirected_adj[t].add(s)
        normal_deg[s] += 1
        normal_deg[t] += 1

    normal_ids = [u["id"] for u in clean_users]
    dept_list = list(by_dept.keys())

    def add_edge(src: str, dst: str, weight: float, created_at: str) -> None:
        if src == dst or (src, dst) in existing_edges:
            return
        existing_edges.add((src, dst))
        edges.append({
            "source": src,
            "target": dst,
            "relation_type": "FOLLOWS",
            "weight": round(weight, 2),
            "created_at": created_at,
        })

    # --- 1. 注入 Spammer (刷粉营销号) ---
    spam_titles = [
        "校园兼职推广", "考研资料代发", "潮鞋福利社长", "驾校团报优惠",
        "副业引流助手", "低价流量卡推广", "优惠券群发号", "免押租房推广",
        "课程代抢助手", "二手数码促销",
    ]
    spam_bios = [
        "日结兼职/校园代理私信秒回，长期有效",
        "全科高分资料低价打包，关注自动发网盘链接",
        "福利折扣每日更新，进群领专属新人券",
        "零门槛校园副业推广，日入百元详询主页",
    ]
    for i in range(1, num_spammers + 1):
        uid = f"{id_prefix}SPAM_{i:02d}"
        dept = dept_list[(i - 1) % len(dept_list)]
        title = spam_titles[(i - 1) % len(spam_titles)]
        age = rng.randint(7, 35)
        users.append({
            "id": uid,
            "username": f"{id_prefix.lower()}spam_promo_{i:02d}",
            "nickname": f"{title}{i:02d}",
            "department": dept,
            "bio": spam_bios[(i - 1) % len(spam_bios)],
            "account_age_days": age,
            "post_count": rng.randint(185, 420),
            "is_anomaly": 1,
            "anomaly_type": "spammer",
        })

        out_k = rng.randint(spammer_out_range[0], spammer_out_range[1])
        targets = pick_low_overlap_targets(normal_ids, undirected_adj, out_k, rng, by_dept=by_dept)
        for t in targets:
            add_edge(uid, t, weight=1.0, created_at=random_date_str(rng, max_days_ago=min(age, 18), min_days_ago=1))

        # 仅 0~2 个正常用户回关
        follow_backs = rng.sample(targets, k=min(len(targets), rng.choice([0, 1, 1, 2])))
        for fb in follow_backs:
            add_edge(fb, uid, weight=1.0, created_at=random_date_str(rng, max_days_ago=min(age, 14), min_days_ago=1))

    # --- 2. 注入 Clique (水军互关团伙，按每组 6 节点构成完全双向子图 K_6 + 协同刷热度) ---
    clique_titles = ["互赞矩阵号", "热度助推号", "控评联动号", "矩阵养号员", "话题冲榜号", "互动水军号"]
    clique_bios = [
        "日常打卡互粉互赞，有粉必回，专注热门话题互动",
        "校园热门榜单分享，专注优质动态转发点赞",
        "矩阵联动日常号，互关秒回不取关",
    ]
    clique_ids: List[str] = []
    for i in range(1, num_cliques_nodes + 1):
        uid = f"{id_prefix}CLQ_{i:02d}"
        clique_ids.append(uid)
        dept = dept_list[(i + 1) % len(dept_list)]
        title = clique_titles[(i - 1) % len(clique_titles)]
        age = rng.randint(15, 48)
        users.append({
            "id": uid,
            "username": f"{id_prefix.lower()}clique_matrix_{i:02d}",
            "nickname": f"{title}{i:02d}",
            "department": dept,
            "bio": clique_bios[(i - 1) % len(clique_bios)],
            "account_age_days": age,
            "post_count": rng.randint(35, 80),
            "is_anomaly": 1,
            "anomaly_type": "clique",
        })

    # 将 clique 划分为若干个 6 人小团伙（如 6 -> 1x6，18 -> 3x6）
    group_size = 6
    # 预先挑选各院系高热度正常骨干作为水军协同刷热度的目标池（彼此跨院系不相邻）
    top_kols_by_dept: List[str] = []
    for d in dept_list:
        d_sorted = sorted(by_dept[d], key=lambda x: normal_deg[x], reverse=True)
        if d_sorted:
            top_kols_by_dept.extend(d_sorted[:3])

    for g_start in range(0, len(clique_ids), group_size):
        group = clique_ids[g_start:g_start + group_size]
        # 团伙内部全连接双向互关
        for idx_a in range(len(group)):
            for idx_b in range(idx_a + 1, len(group)):
                ua, ub = group[idx_a], group[idx_b]
                c_date = random_date_str(rng, max_days_ago=15, min_days_ago=3)
                add_edge(ua, ub, weight=rng.uniform(2.2, 3.0), created_at=c_date)
                add_edge(ub, ua, weight=rng.uniform(2.2, 3.0), created_at=c_date)

        # 协同刷热度：同一团伙统一单向关注 4 个跨院高热度目标（加 0~1 个随机目标），总有向度控制在 14~15
        shared_targets = pick_low_overlap_targets(top_kols_by_dept, undirected_adj, 4, rng)
        for member_idx, member_id in enumerate(group):
            member_targets = list(shared_targets)
            if member_idx % 2 == 1:
                extra_pool = [
                    nid for nid in top_kols_by_dept
                    if nid not in member_targets and not (undirected_adj[nid] & set(member_targets))
                ]
                if extra_pool:
                    member_targets.append(rng.choice(extra_pool))
            for tgt in member_targets:
                add_edge(
                    member_id,
                    tgt,
                    weight=1.0,
                    created_at=random_date_str(rng, max_days_ago=12, min_days_ago=1),
                )

    # --- 3. 注入 Random Bot (跨社群随机扰动机器号) ---
    bot_titles = ["自动抓取节点", "随机巡检机器", "异常探测脚本", "跨圈采集Bot", "幽灵随机号", "聚合爬虫节点"]
    bot_bios = [
        "auto_feed_collector_v2",
        "timeline_sync_worker",
        "",
        "campus_stream_indexer",
    ]
    for i in range(1, num_random_bots + 1):
        uid = f"{id_prefix}BOT_{i:02d}"
        dept = dept_list[(i + 2) % len(dept_list)]
        title = bot_titles[(i - 1) % len(bot_titles)]
        age = rng.randint(5, 30)
        users.append({
            "id": uid,
            "username": f"{id_prefix.lower()}random_bot_{i:02d}",
            "nickname": f"{title}{i:02d}",
            "department": dept,
            "bio": bot_bios[(i - 1) % len(bot_bios)],
            "account_age_days": age,
            "post_count": rng.randint(0, 8),
            "is_anomaly": 1,
            "anomaly_type": "random_bot",
        })

        total_links = rng.randint(bot_deg_range[0], bot_deg_range[1])
        peers = pick_low_overlap_targets(normal_ids, undirected_adj, total_links, rng, by_dept=by_dept)
        # 约 78% 为机器主动单向抓取关注，22% 为零散被关注（无双向互关，无三角闭合）
        out_cut = int(round(total_links * 0.78))
        for idx_p, peer in enumerate(peers):
            c_date = random_date_str(rng, max_days_ago=min(age, 15), min_days_ago=1)
            if idx_p < out_cut:
                add_edge(uid, peer, weight=0.8, created_at=c_date)
            else:
                add_edge(peer, uid, weight=0.8, created_at=c_date)

    return users, edges


# ==============================================================================
# 3. SNAP Facebook 真实社交拓扑采样与多核 Holme-Kim 回退生成器 (1000 正常 + 50 异常)
# ==============================================================================


def try_download_snap_facebook(timeout_sec: int = 12) -> Optional[Dict[int, Set[int]]]:
    """尝试从斯坦福 SNAP 官方源下载 facebook_combined.txt.gz 并解析无向邻接表。"""
    print(f"[SNAP] 正在尝试从 {SNAP_FB_URL} 下载真实 Facebook 拓扑...")
    try:
        ctx = ssl.create_default_context()
        req = urllib.request.Request(
            SNAP_FB_URL,
            headers={"User-Agent": "SocialGraphBenchmarkBuilder/1.0"},
        )
        with urllib.request.urlopen(req, timeout=timeout_sec, context=ctx) as resp:
            compressed = resp.read()
        raw_text = gzip.decompress(compressed).decode("utf-8", errors="replace")
        adj: Dict[int, Set[int]] = defaultdict(set)
        for line in raw_text.splitlines():
            parts = line.strip().split()
            if len(parts) < 2:
                continue
            u, v = int(parts[0]), int(parts[1])
            if u != v:
                adj[u].add(v)
                adj[v].add(u)
        if len(adj) >= 1000:
            edge_cnt = sum(len(nbrs) for nbrs in adj.values()) // 2
            print(f"[SNAP] 下载成功！原始 SNAP Facebook 图共 {len(adj)} 节点，{edge_cnt} 条无向边。")
            return adj
    except (urllib.error.URLError, TimeoutError, OSError, EOFError, ValueError) as exc:
        print(f"[SNAP] 外网下载未能完成 ({exc})，将启用多核 Barabási-Albert + Holme-Kim 三角闭合等价基准生成。")
    return None


def sample_connected_snap_subgraph(
    full_adj: Dict[int, Set[int]],
    target_nodes: int = 1000,
    target_undirected_edges: int = 4150,
    max_node_undir_deg: int = 24,
    seed: int = 42,
) -> Tuple[List[int], Set[Tuple[int, int]]]:
    """
    从 SNAP Facebook (4039 节点) 中抽取连通的 1000 节点多社群真实子图：
    - 规避问卷采集中心人造星型节点（ego-centers 如 0/107/1684/1912 动辄 300~1000 度的人造星型伪影），
      若需跨圈桥接则对其度数施加真实社交上限 (<= max_node_undir_deg)；
    - 采用有界度生成树 + 局部三角优先保留策略，将无向边规模控制在 ~4150 条，
      确保保留 SNAP 真实高聚类多社群结构的同时不会产生掩盖异常信号的超巨型星型节点。
    """
    rng = random.Random(seed)
    ego_survey_centers = {0, 107, 348, 414, 686, 698, 1684, 1912, 3437, 3980}

    # 先检查剔除 10 个人造问卷中心后最大连通分量是否 >= target_nodes
    filtered_adj: Dict[int, Set[int]] = {
        u: (nbrs - ego_survey_centers)
        for u, nbrs in full_adj.items()
        if u not in ego_survey_centers
    }
    best_comp: List[int] = []
    seen_all: Set[int] = set()
    for node in sorted(filtered_adj):
        if node in seen_all or not filtered_adj[node]:
            continue
        comp: List[int] = []
        dq: deque[int] = deque([node])
        seen_all.add(node)
        while dq:
            cur = dq.popleft()
            comp.append(cur)
            for nb in filtered_adj[cur]:
                if nb not in seen_all:
                    seen_all.add(nb)
                    dq.append(nb)
        if len(comp) > len(best_comp):
            best_comp = comp

    work_adj = filtered_adj if len(best_comp) >= target_nodes else full_adj
    candidate_pool = set(best_comp) if len(best_comp) >= target_nodes else set(full_adj.keys())

    # 从适中度数节点出发做跨社群受控采样
    start_candidates = [u for u in sorted(candidate_pool) if 12 <= len(work_adj[u]) <= 40]
    start_node = start_candidates[0] if start_candidates else min(candidate_pool)

    sampled: List[int] = []
    sampled_set: Set[int] = set()
    queue: deque[int] = deque([start_node])
    queued: Set[int] = {start_node}

    while queue and len(sampled) < target_nodes:
        curr = queue.popleft()
        sampled.append(curr)
        sampled_set.add(curr)
        if len(sampled) >= target_nodes:
            break

        nbrs = [nb for nb in work_adj[curr] if nb in candidate_pool and nb not in queued]
        nbrs.sort(key=lambda x: (0 if 8 <= len(work_adj[x]) <= 65 else 1, abs(len(work_adj[x]) - 22) + rng.random() * 6))
        for nb in nbrs:
            queued.add(nb)
            queue.append(nb)

    sub_adj: Dict[int, Set[int]] = {u: set() for u in sampled}
    sub_edges: Set[Tuple[int, int]] = set()
    for u in sampled:
        for v in work_adj[u]:
            if v in sampled_set and u < v:
                sub_edges.add((u, v))
                sub_adj[u].add(v)
                sub_adj[v].add(u)

    # 构建有界度连通生成树（使用最小堆优先从当前树度数小的已访问节点扩展，杜绝星型生成树根）
    tree_edges: Set[Tuple[int, int]] = set()
    tree_deg: Counter = Counter()
    visited: Set[int] = {sampled[0]}
    frontier: List[Tuple[int, int, int, int]] = []
    for nb in sorted(sub_adj[sampled[0]]):
        heapq.heappush(frontier, (0, len(sub_adj[nb]), nb, sampled[0]))

    while len(visited) < len(sampled) and frontier:
        p_deg, _, child, parent = heapq.heappop(frontier)
        if child in visited:
            continue
        # 若父节点度数已增长，重新入堆按最新度数竞争
        if tree_deg[parent] > p_deg:
            heapq.heappush(frontier, (tree_deg[parent], len(sub_adj[child]), child, parent))
            continue
        visited.add(child)
        e = (parent, child) if parent < child else (child, parent)
        tree_edges.add(e)
        tree_deg[parent] += 1
        tree_deg[child] += 1
        for nb in sorted(sub_adj[child]):
            if nb not in visited:
                heapq.heappush(frontier, (tree_deg[child], len(sub_adj[nb]), nb, child))

    # 第一步：裁剪超过 max_node_undir_deg 的过高阶枢纽冗余边（保留共同邻居多的三角边与生成树边）
    over_hubs = [u for u in sampled if len(sub_adj[u]) > max_node_undir_deg]
    over_hubs.sort(key=lambda u: len(sub_adj[u]), reverse=True)
    for u in over_hubs:
        if len(sub_adj[u]) <= max_node_undir_deg:
            continue
        inc = []
        for v in list(sub_adj[u]):
            e = (u, v) if u < v else (v, u)
            if e in tree_edges or len(sub_adj[v]) <= 5:
                continue
            common_tri = len(sub_adj[u] & sub_adj[v])
            inc.append((common_tri, -len(sub_adj[v]), e, v))
        # 优先移除共同邻居少且对端度数高的边，保留局部三角结构
        inc.sort(key=lambda x: (x[0], x[1]))
        for _, _, e, v in inc:
            if len(sub_adj[u]) <= max_node_undir_deg:
                break
            if len(sub_adj[v]) <= 5:
                continue
            sub_edges.remove(e)
            sub_adj[u].remove(v)
            sub_adj[v].remove(u)

    # 第二步：若总无向边仍高于 target_undirected_edges，优先削减共同邻居少的长程冗余边，最大化保留真实社群三角闭合
    if len(sub_edges) > target_undirected_edges:
        removable = [e for e in sub_edges if e not in tree_edges]
        removable.sort(
            key=lambda e: (
                len(sub_adj[e[0]] & sub_adj[e[1]]),
                -(len(sub_adj[e[0]]) + len(sub_adj[e[1]])),
            )
        )
        for u, v in removable:
            if len(sub_edges) <= target_undirected_edges:
                break
            if len(sub_adj[u]) <= 5 or len(sub_adj[v]) <= 5:
                continue
            sub_edges.remove((u, v))
            sub_adj[u].remove(v)
            sub_adj[v].remove(u)

    return sampled, sub_edges


def generate_holme_kim_multicore_fallback(
    target_nodes: int = 1000,
    num_communities: int = 8,
    seed: int = 42,
) -> Tuple[List[int], Set[Tuple[int, int]]]:
    """
    当外网无法访问 SNAP 时，使用多核 Barabási-Albert + Holme-Kim 三角闭合算法
    生成具有真实无标度特性与高局部聚类系数 (~0.40) 的 1000 节点连通多社群基准图。
    """
    rng = random.Random(seed)
    nodes = list(range(target_nodes))
    adj: Dict[int, Set[int]] = {u: set() for u in nodes}
    edges: Set[Tuple[int, int]] = set()

    def add_undirected(u: int, v: int) -> bool:
        if u == v:
            return False
        a, b = (u, v) if u < v else (v, u)
        if (a, b) in edges:
            return False
        edges.add((a, b))
        adj[u].add(v)
        adj[v].add(u)
        return True

    # 将 1000 节点划分为 8 个规模在 110~140 之间的核心社群
    sizes = [138, 134, 130, 126, 124, 120, 116, 112]
    comm_slices: List[List[int]] = []
    offset = 0
    for sz in sizes[:num_communities]:
        comm_slices.append(nodes[offset:offset + sz])
        offset += sz

    # 每个社群内部执行 Holme-Kim (m=4, 三角闭合概率 p=0.84)，并对单节点度数设温和软上限 34
    for members in comm_slices:
        core = members[:5]
        for i in range(len(core)):
            for j in range(i + 1, len(core)):
                add_undirected(core[i], core[j])

        existing = list(core)
        for new_node in members[5:]:
            m_links = 4
            # 第 1 条边按度数优先连接 (Barabási-Albert)
            candidates = [x for x in existing if len(adj[x]) < 32] or existing
            weights = [len(adj[x]) + 1 for x in candidates]
            first_anchor = rng.choices(candidates, weights=weights, k=1)[0]
            add_undirected(new_node, first_anchor)
            anchors = [first_anchor]

            while len(adj[new_node]) < m_links:
                last_anchor = anchors[-1]
                tri_pool = [
                    nb for nb in adj[last_anchor]
                    if nb != new_node and nb not in adj[new_node] and len(adj[nb]) < 34
                ]
                if tri_pool and rng.random() < 0.84:
                    chosen = rng.choice(tri_pool)
                else:
                    rem = [x for x in existing if x not in adj[new_node] and len(adj[x]) < 34]
                    if not rem:
                        break
                    rem_w = [len(adj[x]) + 1 for x in rem]
                    chosen = rng.choices(rem, weights=rem_w, k=1)[0]
                if add_undirected(new_node, chosen):
                    anchors.append(chosen)

            existing.append(new_node)

    # 跨社群桥接边 (~320 条)，确保全图强连通且跨圈最短路径在 3~5 跳
    for idx in range(len(comm_slices)):
        c1 = comm_slices[idx]
        c2 = comm_slices[(idx + 1) % len(comm_slices)]
        add_undirected(c1[0], c2[0])
        add_undirected(c1[1], c2[2])

    bridge_added = 0
    attempts = 0
    while bridge_added < 310 and attempts < 5000:
        attempts += 1
        c1, c2 = rng.sample(comm_slices, 2)
        u = rng.choice(c1)
        v = rng.choice(c2)
        if len(adj[u]) >= 34 or len(adj[v]) >= 34:
            continue
        if add_undirected(u, v):
            bridge_added += 1
            if rng.random() < 0.30 and bridge_added < 310:
                v_nbs = [w for w in adj[v] if w != u and w not in adj[u] and len(adj[w]) < 34]
                if v_nbs and add_undirected(u, rng.choice(v_nbs)):
                    bridge_added += 1

    return nodes, edges


def detect_balanced_communities(
    nodes: List[int],
    undirected_edges: Set[Tuple[int, int]],
    community_names: List[str],
    seed: int = 42,
) -> Dict[int, str]:
    """
    使用带容量约束的标签传播算法 (Constrained Label Propagation) 将采样得到的无向拓扑
    划分为 8 个真实的拓扑社群，使前端按 department 筛选与着色时展现真实团簇结构。
    """
    rng = random.Random(seed)
    adj: Dict[int, List[int]] = defaultdict(list)
    for u, v in undirected_edges:
        adj[u].append(v)
        adj[v].append(u)

    k = len(community_names)
    # 选取彼此距离较远的 k 个高局部度种子作为初始社群中心
    sorted_by_deg = sorted(nodes, key=lambda x: len(adj[x]), reverse=True)
    seeds: List[int] = [sorted_by_deg[0]]
    while len(seeds) < k:
        best_node = None
        best_overlap = 10**9
        for cand in sorted_by_deg[:350]:
            if cand in seeds:
                continue
            overlap = sum(1 for s in seeds if cand in adj[s] or ( set(adj[cand]) & set(adj[s]) ))
            if overlap < best_overlap:
                best_overlap = overlap
                best_node = cand
                if overlap == 0:
                    break
        seeds.append(best_node if best_node is not None else sorted_by_deg[len(seeds)])

    labels: Dict[int, int] = {}
    counts: Counter = Counter()
    max_cap = int(math.ceil(len(nodes) / k * 1.38))

    # BFS 预分配初始社群标签
    q: deque[int] = deque()
    for idx, s in enumerate(seeds):
        labels[s] = idx
        counts[idx] += 1
        q.append(s)

    while q:
        u = q.popleft()
        lu = labels[u]
        for v in adj[u]:
            if v not in labels:
                target_lbl = lu if counts[lu] < max_cap else min(range(k), key=lambda c: counts[c])
                labels[v] = target_lbl
                counts[target_lbl] += 1
                q.append(v)

    for u in nodes:
        if u not in labels:
            lbl = min(range(k), key=lambda c: counts[c])
            labels[u] = lbl
            counts[lbl] += 1

    # 多轮容量约束标签传播微调，提高模块度
    order = list(nodes)
    for _ in range(12):
        rng.shuffle(order)
        moved = 0
        for u in order:
            if not adj[u]:
                continue
            cur = labels[u]
            vote = Counter(labels[nb] for nb in adj[u])
            best_lbl, _ = max(
                vote.items(),
                key=lambda kv: (kv[1], -counts[kv[0]]),
            )
            if best_lbl != cur and counts[best_lbl] < max_cap and counts[cur] > len(nodes) // (k * 2):
                counts[cur] -= 1
                counts[best_lbl] += 1
                labels[u] = best_lbl
                moved += 1
        if moved == 0:
            break

    return {u: community_names[labels[u]] for u in nodes}


def build_snap_facebook_dataset(seed: int = 20260401) -> Tuple[List[dict], List[dict], str]:
    """
    构建 1050 节点（1000 正常 + 50 异常）的 SNAP Facebook 真实社交网络基准集。
    总有向边数控制在 6000 ~ 10000 条之间。
    """
    rng = random.Random(seed)
    full_snap = try_download_snap_facebook(timeout_sec=12)
    if full_snap is not None:
        raw_nodes, raw_undirected_edges = sample_connected_snap_subgraph(
            full_snap,
            target_nodes=1000,
            target_undirected_edges=4150,
            seed=seed,
        )
        source_tag = "SNAP facebook_combined.txt.gz 真实拓扑子图"
    else:
        raw_nodes, raw_undirected_edges = generate_holme_kim_multicore_fallback(
            target_nodes=1000,
            num_communities=len(FB_COMMUNITIES),
            seed=seed,
        )
        source_tag = "多核 Barabási-Albert + Holme-Kim 三角闭合等价基准图"

    comm_map = detect_balanced_communities(raw_nodes, raw_undirected_edges, FB_COMMUNITIES, seed=seed)
    identities = generate_unique_chinese_identities(len(raw_nodes), rng, username_prefix="fb_")

    raw_to_uid: Dict[int, str] = {}
    clean_users: List[dict] = []
    user_age: Dict[str, int] = {}
    raw_deg: Counter = Counter()
    for u, v in raw_undirected_edges:
        raw_deg[u] += 1
        raw_deg[v] += 1

    for idx, raw_u in enumerate(raw_nodes, start=1):
        uid = f"FB_{idx:04d}"
        raw_to_uid[raw_u] = uid
        nickname, username = identities[idx - 1]
        dept = comm_map[raw_u]
        bios = FB_BIOS[dept]
        age = rng.randint(180, 1500)
        user_age[uid] = age
        post_cnt = max(10, min(260, int(15 + raw_deg[raw_u] * 3.5 + rng.randint(-5, 25))))

        clean_users.append({
            "id": uid,
            "username": username,
            "nickname": nickname,
            "department": dept,
            "bio": bios[idx % len(bios)],
            "account_age_days": age,
            "post_count": post_cnt,
            "is_anomaly": 0,
            "anomaly_type": "normal",
        })

    # 将无向好友关系转化为真实有向社交关注边 (~68% 双向互关 + ~32% 单向关注)
    clean_edges: List[dict] = []
    for raw_u, raw_v in sorted(raw_undirected_edges):
        uid_u = raw_to_uid[raw_u]
        uid_v = raw_to_uid[raw_v]
        same_comm = comm_map[raw_u] == comm_map[raw_v]
        max_days = max(30, min(user_age[uid_u], user_age[uid_v]) - 5)
        c_date = random_date_str(rng, max_days_ago=max_days, min_days_ago=15)

        if rng.random() < 0.68:
            clean_edges.append({
                "source": uid_u,
                "target": uid_v,
                "relation_type": "FOLLOWS",
                "weight": round(rng.uniform(1.3, 2.6) if same_comm else rng.uniform(1.0, 1.8), 2),
                "created_at": c_date,
            })
            clean_edges.append({
                "source": uid_v,
                "target": uid_u,
                "relation_type": "FOLLOWS",
                "weight": round(rng.uniform(1.3, 2.6) if same_comm else rng.uniform(1.0, 1.8), 2),
                "created_at": c_date,
            })
        else:
            # 单向关注倾向于从低度用户指向高度活跃用户（附 25% 随机反向以保持自然分布）
            if raw_deg[raw_u] <= raw_deg[raw_v]:
                src, dst = (uid_u, uid_v) if rng.random() < 0.75 else (uid_v, uid_u)
            else:
                src, dst = (uid_v, uid_u) if rng.random() < 0.75 else (uid_u, uid_v)
            clean_edges.append({
                "source": src,
                "target": dst,
                "relation_type": "FOLLOWS",
                "weight": round(rng.uniform(1.0, 1.8), 2),
                "created_at": c_date,
            })

    # 按 5% 比例注入 50 个异常节点：20 spammer + 18 clique (3x6) + 12 random_bot
    all_users, all_edges = inject_three_mode_anomalies(
        clean_users=clean_users,
        clean_edges=clean_edges,
        num_spammers=20,
        num_cliques_nodes=18,
        num_random_bots=12,
        id_prefix="FB_",
        spammer_out_range=(55, 80),
        bot_deg_range=(22, 30),
        seed=seed + 99,
    )
    return all_users, all_edges, source_tag


# ==============================================================================
# 4. 落盘写入、契约校验与图拓扑统计基准验证
# ==============================================================================


def save_preset_dataset(
    preset_id: str,
    name: str,
    description: str,
    users: List[dict],
    edges: List[dict],
) -> Path:
    out_dir = PRESETS_DIR / preset_id
    out_dir.mkdir(parents=True, exist_ok=True)

    users_path = out_dir / "users.csv"
    edges_path = out_dir / "edges.csv"
    meta_path = out_dir / "meta.json"

    with users_path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=USER_COLUMNS)
        writer.writeheader()
        for u in users:
            writer.writerow({col: u[col] for col in USER_COLUMNS})

    with edges_path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=EDGE_COLUMNS)
        writer.writeheader()
        for e in edges:
            writer.writerow({col: e[col] for col in EDGE_COLUMNS})

    anomaly_count = sum(1 for u in users if int(u["is_anomaly"]) == 1)
    meta = {
        "id": preset_id,
        "name": name,
        "description": description,
        "node_count": len(users),
        "edge_count": len(edges),
        "anomaly_count": anomaly_count,
    }
    with meta_path.open("w", encoding="utf-8") as f:
        json.dump(meta, f, ensure_ascii=False, indent=2)
        f.write("\n")

    return out_dir


def verify_and_summarize_dataset(preset_dir: Path) -> dict:
    """重新从磁盘读取生成的 CSV 与 meta.json，做 100% 契约一致性检查并计算拓扑特征均值。"""
    users_path = preset_dir / "users.csv"
    edges_path = preset_dir / "edges.csv"
    meta_path = preset_dir / "meta.json"

    assert users_path.exists() and users_path.stat().st_size > 0, f"{users_path} 缺失或为空"
    assert edges_path.exists() and edges_path.stat().st_size > 0, f"{edges_path} 缺失或为空"
    assert meta_path.exists() and meta_path.stat().st_size > 0, f"{meta_path} 缺失或为空"

    meta = json.loads(meta_path.read_text(encoding="utf-8"))

    with users_path.open("r", encoding="utf-8", newline="") as f:
        u_reader = csv.DictReader(f)
        assert u_reader.fieldnames == USER_COLUMNS, f"users.csv 列名不匹配: {u_reader.fieldnames}"
        users = list(u_reader)

    with edges_path.open("r", encoding="utf-8", newline="") as f:
        e_reader = csv.DictReader(f)
        assert e_reader.fieldnames == EDGE_COLUMNS, f"edges.csv 列名不匹配: {e_reader.fieldnames}"
        edges = list(e_reader)

    user_ids = [u["id"] for u in users]
    assert len(user_ids) == len(set(user_ids)), f"{preset_dir.name}: 存在重复用户 ID"
    usernames = [u["username"] for u in users]
    assert len(usernames) == len(set(usernames)), f"{preset_dir.name}: 存在重复 username"
    valid_ids = set(user_ids)
    allowed_types = {"normal", "spammer", "clique", "random_bot"}

    for u in users:
        assert int(u["is_anomaly"]) in (0, 1), f"非法 is_anomaly: {u}"
        assert u["anomaly_type"] in allowed_types, f"非法 anomaly_type: {u}"
        if int(u["is_anomaly"]) == 0:
            assert u["anomaly_type"] == "normal"
        else:
            assert u["anomaly_type"] != "normal"

    seen_pairs: Set[Tuple[str, str]] = set()
    out_nbrs: Dict[str, Set[str]] = {uid: set() for uid in user_ids}
    in_nbrs: Dict[str, Set[str]] = {uid: set() for uid in user_ids}
    undir_nbrs: Dict[str, Set[str]] = {uid: set() for uid in user_ids}

    for e in edges:
        s, t = e["source"], e["target"]
        assert s in valid_ids and t in valid_ids, f"{preset_dir.name}: 存在悬空节点边 ({s} -> {t})"
        assert s != t, f"{preset_dir.name}: 存在自环边 ({s})"
        assert (s, t) not in seen_pairs, f"{preset_dir.name}: 存在重复有向边 ({s} -> {t})"
        float(e["weight"])
        seen_pairs.add((s, t))
        out_nbrs[s].add(t)
        in_nbrs[t].add(s)
        undir_nbrs[s].add(t)
        undir_nbrs[t].add(s)

    anomaly_cnt = sum(1 for u in users if int(u["is_anomaly"]) == 1)
    assert meta["node_count"] == len(users), "meta.node_count 与 users.csv 行数不一致"
    assert meta["edge_count"] == len(edges), "meta.edge_count 与 edges.csv 行数不一致"
    assert meta["anomaly_count"] == anomaly_cnt, "meta.anomaly_count 与异常节点数不一致"

    # 计算无向局部聚类系数、互关率、出入度比与 PageRank
    clustering: Dict[str, float] = {}
    reciprocity: Dict[str, float] = {}
    dir_degree: Dict[str, int] = {}
    undir_degree: Dict[str, int] = {}
    in_out_ratio: Dict[str, float] = {}

    for uid in user_ids:
        nbs = list(undir_nbrs[uid])
        k = len(nbs)
        undir_degree[uid] = k
        in_d = len(in_nbrs[uid])
        out_d = len(out_nbrs[uid])
        dir_degree[uid] = in_d + out_d
        in_out_ratio[uid] = (out_d + 1.0) / (in_d + 1.0)

        mutual_cnt = len(in_nbrs[uid] & out_nbrs[uid])
        reciprocity[uid] = (mutual_cnt / k) if k > 0 else 0.0

        if k < 2:
            clustering[uid] = 0.0
        else:
            links = 0
            for i in range(k):
                ni = nbs[i]
                ni_set = undir_nbrs[ni]
                for j in range(i + 1, k):
                    if nbs[j] in ni_set:
                        links += 1
            clustering[uid] = (2.0 * links) / (k * (k - 1))

    # 幂迭代计算有向 PageRank (d=0.85)
    n_nodes = len(user_ids)
    pr: Dict[str, float] = {uid: 1.0 / n_nodes for uid in user_ids}
    damping = 0.85
    for _ in range(40):
        dangling_mass = sum(pr[uid] for uid in user_ids if not out_nbrs[uid])
        base_val = (1.0 - damping) / n_nodes + damping * dangling_mass / n_nodes
        new_pr = {uid: base_val for uid in user_ids}
        for uid in user_ids:
            outs = out_nbrs[uid]
            if outs:
                share = damping * pr[uid] / len(outs)
                for dst in outs:
                    new_pr[dst] += share
        pr = new_pr

    avg_nb_deg: Dict[str, float] = {}
    for uid in user_ids:
        nbs = undir_nbrs[uid]
        avg_nb_deg[uid] = (sum(dir_degree[nb] for nb in nbs) / len(nbs)) if nbs else 0.0

    # 按类型汇总均值
    by_type: Dict[str, List[str]] = defaultdict(list)
    for u in users:
        by_type[u["anomaly_type"]].append(u["id"])

    type_stats: Dict[str, dict] = {}
    for atype in ["normal", "spammer", "clique", "random_bot"]:
        ids = by_type.get(atype, [])
        if not ids:
            continue
        m = len(ids)
        type_stats[atype] = {
            "count": m,
            "avg_dir_degree": round(sum(dir_degree[x] for x in ids) / m, 2),
            "avg_undir_degree": round(sum(undir_degree[x] for x in ids) / m, 2),
            "avg_out_degree": round(sum(len(out_nbrs[x]) for x in ids) / m, 2),
            "avg_in_degree": round(sum(len(in_nbrs[x]) for x in ids) / m, 2),
            "avg_in_out_ratio": round(sum(in_out_ratio[x] for x in ids) / m, 2),
            "avg_clustering": round(sum(clustering[x] for x in ids) / m, 4),
            "avg_reciprocity": round(sum(reciprocity[x] for x in ids) / m, 4),
            "avg_neighbor_deg": round(sum(avg_nb_deg[x] for x in ids) / m, 2),
            "avg_pagerank": round(sum(pr[x] for x in ids) / m, 6),
        }

    return {
        "meta": meta,
        "type_stats": type_stats,
    }


def print_dataset_report(title: str, summary: dict) -> None:
    meta = summary["meta"]
    print("=" * 94)
    print(f"[{meta['id']}] {title}")
    print(f"  节点数: {meta['node_count']} | 有向边数: {meta['edge_count']} | 异常节点数: {meta['anomaly_count']}")
    print("-" * 94)
    header = (
        f"  {'类型':<12} {'数量':>5} {'总有向度':>8} {'出度':>7} {'入度':>7} "
        f"{'出/入比':>8} {'聚类系数':>9} {'互关率':>8} {'邻居均度':>9} {'PageRank':>10}"
    )
    print(header)
    for atype, st in summary["type_stats"].items():
        print(
            f"  {atype:<12} {st['count']:>5} {st['avg_dir_degree']:>8.2f} "
            f"{st['avg_out_degree']:>7.2f} {st['avg_in_degree']:>7.2f} "
            f"{st['avg_in_out_ratio']:>8.2f} {st['avg_clustering']:>9.4f} "
            f"{st['avg_reciprocity']:>8.4f} {st['avg_neighbor_deg']:>9.2f} "
            f"{st['avg_pagerank']:>10.6f}"
        )


def main() -> None:
    UPLOADS_GITKEEP.parent.mkdir(parents=True, exist_ok=True)
    if not UPLOADS_GITKEEP.exists():
        UPLOADS_GITKEEP.write_text("", encoding="utf-8")

    # 1. 构建中文校园纯净社交网络 (300 节点，无异常)
    clean_users, clean_edges = build_campus_clean_dataset(seed=20260315)
    clean_dir = save_preset_dataset(
        preset_id="campus_social_clean",
        name="中文校园纯净社交网络（无异常基线）",
        description="300 名跨院系学生的真实感社群关系图，无预置异常，适合现场演示在线异常注入",
        users=clean_users,
        edges=clean_edges,
    )

    # 2. 在纯净校园图基础上注入 18 个三模式异常节点 (7 spammer + 6 clique + 5 random_bot)
    campus_users, campus_edges = inject_three_mode_anomalies(
        clean_users=clean_users,
        clean_edges=clean_edges,
        num_spammers=7,
        num_cliques_nodes=6,
        num_random_bots=5,
        id_prefix="U_",
        spammer_out_range=(48, 70),
        bot_deg_range=(18, 25),
        seed=20260316,
    )
    campus_dir = save_preset_dataset(
        preset_id="campus_social",
        name="中文校园社交网络（含预注入异常）",
        description="300 名校园用户与 18 个三类典型异常账号，含院系社群结构，适合开箱演示",
        users=campus_users,
        edges=campus_edges,
    )

    # 3. 构建 SNAP Facebook 真实社交网络拓扑基准集 (~1050 节点, 50 个三模式异常)
    fb_users, fb_edges, fb_source = build_snap_facebook_dataset(seed=20260401)
    fb_dir = save_preset_dataset(
        preset_id="snap_facebook",
        name="SNAP Facebook 真实社交拓扑基准集",
        description=f"基于斯坦福 {fb_source} 构建的千节点多社群基准图，含 50 个三模式预注入异常账号，适合大规模算法对比与多跳性能实验",
        users=fb_users,
        edges=fb_edges,
    )

    # 4. 全面校验并打印拓扑统计指标
    print("\n预置数据集生成完毕，开始执行契约一致性与拓扑分离度验收...\n")
    s_clean = verify_and_summarize_dataset(clean_dir)
    s_campus = verify_and_summarize_dataset(campus_dir)
    s_fb = verify_and_summarize_dataset(fb_dir)

    print_dataset_report("中文校园纯净社交网络（无异常基线）", s_clean)
    print_dataset_report("中文校园社交网络（含 18 个三模式异常）", s_campus)
    print_dataset_report(f"真实社交拓扑基准测试集 ({fb_source})", s_fb)
    print("=" * 94)
    print("全部 3 套数据集均通过 UTF-8、无重复边、无悬空节点、契约字段 100% 校验！")


if __name__ == "__main__":
    main()
