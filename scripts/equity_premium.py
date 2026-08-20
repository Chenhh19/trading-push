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
            print(f"沪深300 PE(TTM) [乐咕乐股×{PE_CALIBRATION_RATIO}]: {pe_raw} → {pe:.2f}")
            return round(pe, 2)
    except Exception as e:
        print(f"乐咕乐股PE获取失败: {e}")

    print("所有PE数据源均失败")
    return None


def get_10y_bond_yield():
    """获取10年期国债收益率"""
    try:
        df = ak.bond_zh_us_rate()
        if df is not None and not df.empty:
            col = None
            for c in df.columns:
                if "国债" in c and "10" in c:
                    col = c
                    break
            if col is None:
                print(f"国债收益率列名未找到，可用列: {df.columns.tolist()}")
            else:
                val = df[df[col].notna()].iloc[-1][col]
                if pd.notna(val):
                    bond_yield = float(val)
                    print(f"10年期国债收益率 [中美利率] 列={col}: {bond_yield}%")
                    return bond_yield
    except Exception as e:
        print(f"中美利率国债获取失败: {e}")

    try:
        today = datetime.now().strftime("%Y%m%d")
        week_ago = (datetime.now() - timedelta(days=7)).strftime("%Y%m%d")
        df = ak.bond_china_yield(start_date=week_ago, end_date=today)
        guozhai = df[df["曲线名称"] == "中债国债收益率曲线"]
        if not guozhai.empty:
            bond_yield = float(guozhai.iloc[-1]["10年"])
            print(f"10年期国债收益率 [中债估值]: {bond_yield}%")
            return bond_yield
    except Exception as e:
        print(f"中债估值国债获取失败: {e}")

    print("所有国债收益率数据源均失败")
    return None


def get_historical_premium():
    """获取历史溢价指数用于计算百分位"""
    try:
        df_pe = ak.stock_index_pe_lg(symbol="沪深300")
        df_pe = df_pe[['日期', '指数', '滚动市盈率']].copy()
        df_pe = df_pe.rename(columns={'指数': 'hs300_close', '滚动市盈率': 'pe_ttm_raw'})
        df_pe['日期'] = pd.to_datetime(df_pe['日期'])
        df_pe['pe_ttm'] = df_pe['pe_ttm_raw'] * PE_CALIBRATION_RATIO

        df_bond = ak.bond_zh_us_rate()
        bond_col = None
        for c in df_bond.columns:
            if "国债" in c and "10" in c:
                bond_col = c
                break
        if bond_col is None:
            print(f"历史国债收益率列名未找到: {df_bond.columns.tolist()}")
            return pd.DataFrame()
        df_bond = df_bond[['日期', bond_col]].copy()
        df_bond = df_bond.rename(columns={bond_col: 'bond_10y'})
        df_bond['日期'] = pd.to_datetime(df_bond['日期'])
        df_bond = df_bond.dropna(subset=['bond_10y'])

        df = pd.merge(df_pe, df_bond, on='日期', how='inner')
        df = df.sort_values('日期').reset_index(drop=True)
        df['ep'] = (1 / df['pe_ttm']) * 100
        df['premium'] = df['ep'] - df['bond_10y']
        print(f"历史溢价指数: {len(df)}条")
        return df
    except Exception as e:
        print(f"历史数据获取失败: {e}")
        return pd.DataFrame()


def main():
    print("=== 股权溢价指数日报 ===")
    pe = get_hs300_pe()
    bond_yield = get_10y_bond_yield()

    if pe is None or bond_yield is None:
        notify("⚠️ 股权溢价指数日报", "数据获取失败，请检查")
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
