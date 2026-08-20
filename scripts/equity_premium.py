#!/usr/bin/env python3
"""股权溢价指数推送脚本（GitHub Actions版）

从环境变量读取飞书配置，不依赖原项目的config和.env文件。
"""
import os
import sys
import json
from datetime import datetime, timedelta
from pathlib import Path

import akshare as ak
import pandas as pd

# 添加项目根目录到path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from scripts.feishu_notify import notify

PE_CALIBRATION_RATIO = 1.088


def get_hs300_pe():
    """获取沪深300最新PE(TTM)"""
    try:
        df = ak.stock_zh_index_value_csindex(symbol="000300")
        if df is not None and not df.empty:
            pe = float(df.iloc[0]["市盈率1"])
            print(f"沪深300 PE(TTM) [中证指数官网]: {pe}")
            return pe
    except Exception as e:
        print(f"中证指数PE获取失败: {e}")

    try:
        df = ak.stock_index_pe_lg(symbol="沪深300")
        if df is not None and not df.empty:
            pe_raw = float(df.iloc[-1]["滚动市盈率"])
            pe = pe_raw * PE_CALIBRATION_RATIO
            print(f"沪深300 PE(TTM) [乐咕乐股×{PE_CALIBRATION_RATIO}]: {pe}")
            return pe
    except Exception as e:
        print(f"乐咕PE获取失败: {e}")

    return None


def get_10y_bond_yield():
    """获取10年期国债收益率"""
    try:
        df = ak.bond_zh_us_rate()
        if df is not None and not df.empty:
            latest = df[df["国债收益率10年"].notna()].iloc[-1]
            yield_val = float(latest["国债收益率10年"])
            print(f"10年期国债收益率 [中美利率]: {yield_val}%")
            return yield_val
    except Exception as e:
        print(f"国债收益率获取失败: {e}")
    return None


def get_historical_premium():
    """获取历史溢价指数用于计算百分位"""
    try:
        df = ak.stock_index_pe_lg(symbol="沪深300")
        if df is None or df.empty:
            return pd.DataFrame()
        df["pe_calibrated"] = df["滚动市盈率"] * PE_CALIBRATION_RATIO
        df["ep"] = (1 / df["pe_calibrated"]) * 100

        bond_df = ak.bond_zh_us_rate()
        bond_df = bond_df.dropna(subset=["国债收益率10年"]).copy()
        bond_df["日期"] = pd.to_datetime(bond_df["日期"])
        df["日期"] = pd.to_datetime(df["日期"])
        df = df.merge(bond_df[["日期", "国债收益率10年"]], on="日期", how="inner")
        df["premium"] = df["ep"] - df["国债收益率10年"]
        print(f"历史溢价指数: {len(df)}条")
        return df
    except Exception as e:
        print(f"历史溢价指数获取失败: {e}")
        return pd.DataFrame()


def main():
    print("=== 股权溢价指数日报 ===")
    pe = get_hs300_pe()
    if pe is None:
        print("PE获取失败，退出")
        return

    bond_yield = get_10y_bond_yield()
    if bond_yield is None:
        print("国债收益率获取失败，退出")
        return

    ep = (1 / pe) * 100
    premium = ep - bond_yield

    if premium > 6:
        signal_desc = "建仓/加仓"
    elif premium < 3:
        signal_desc = "减仓/清仓"
    else:
        signal_desc = "持有不动"

    percentile = None
    try:
        df_hist = get_historical_premium()
        if not df_hist.empty:
            percentile = round((df_hist["premium"] <= premium).sum() / len(df_hist) * 100, 1)
    except Exception as e:
        print(f"百分位计算失败: {e}")

    date = datetime.now().strftime("%Y-%m-%d")

    title = f"📊 沪深300股权溢价指数日报 {date}"
    body = (
        f"日期: {date}\n"
        f"PE(TTM): {round(pe, 2)}\n"
        f"盈利收益率: {round(ep, 2)}%\n"
        f"国债收益率: {round(bond_yield, 2)}%\n"
        f"溢价指数: {round(premium, 2)}%\n"
        f"历史百分位: {percentile}%\n"
        f"信号: {signal_desc}\n\n"
        f"——GitHub Actions自动推送"
    )

    notify(title, body)
    print(f"溢价指数推送完成: {round(premium, 2)}%, 信号: {signal_desc}")


if __name__ == "__main__":
    main()
