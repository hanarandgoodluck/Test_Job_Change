import { theme as antdTheme } from 'antd'
import type { ThemeConfig } from 'antd'

/**
 * 全站唯一主题来源。页面里禁止写死颜色，一律走 token。
 * 主色 #2A6F68（青绿）· 三级圆角 14/10/6 · 二级阴影 · 8px 栅格
 */

const FONT_FAMILY = `Inter, -apple-system, BlinkMacSystemFont, "PingFang SC", "Microsoft YaHei", sans-serif`

const shared = {
  colorPrimary: '#2A6F68',
  colorInfo: '#2A6F68',
  colorSuccess: '#3F8F5B',
  colorWarning: '#D48806',
  colorError: '#C0392B',
  borderRadius: 10,
  borderRadiusLG: 14,
  borderRadiusSM: 6,
  fontFamily: FONT_FAMILY,
  fontSize: 14,
  controlHeight: 36,
  wireframe: false,
  motionDurationMid: '0.2s',
}

export function getTheme(dark: boolean): ThemeConfig {
  if (dark) {
    return {
      algorithm: antdTheme.darkAlgorithm,
      token: {
        ...shared,
        colorBgLayout: '#141917',
        colorBgContainer: '#1C2321',
        colorBgElevated: '#222A28',
        colorBorderSecondary: '#2A3330',
        colorText: '#E6EBE9',
        colorTextSecondary: '#9FB0AB',
        colorTextTertiary: '#6F807B',
        boxShadowSecondary: '0 1px 2px rgba(0,0,0,.3), 0 8px 24px rgba(0,0,0,.28)',
      },
      components: {
        Layout: {
          siderBg: '#191F1D',
          headerBg: '#191F1D',
          bodyBg: '#141917',
          headerHeight: 64,
          headerPadding: '0 24px',
        },
        Menu: {
          itemHeight: 40,
          itemBorderRadius: 8,
          itemBg: 'transparent',
          itemSelectedBg: 'rgba(42,111,104,.32)',
          itemSelectedColor: '#7FD3C7',
          itemHoverBg: 'rgba(255,255,255,.04)',
          iconSize: 16,
        },
        Card: { paddingLG: 20, colorBorderSecondary: '#2A3330' },
        Table: { headerBg: '#202826', headerColor: '#9FB0AB', cellPaddingBlock: 14 },
        Tag: { borderRadiusSM: 6 },
        Statistic: { titleFontSize: 13, contentFontSize: 26 },
      },
    }
  }

  return {
    algorithm: antdTheme.defaultAlgorithm,
    token: {
      ...shared,
      colorBgLayout: '#F6F7F5',
      colorBgContainer: '#FFFFFF',
      colorBorderSecondary: '#EDEFEC',
      colorText: '#1F2A28',
      colorTextSecondary: '#5C6B67',
      colorTextTertiary: '#93A19C',
      boxShadowSecondary: '0 1px 2px rgba(16,24,40,.06), 0 4px 16px rgba(16,24,40,.06)',
    },
    components: {
      Layout: {
        siderBg: '#FFFFFF',
        headerBg: '#FFFFFF',
        bodyBg: '#F6F7F5',
        headerHeight: 64,
        headerPadding: '0 24px',
      },
      Menu: {
        itemHeight: 40,
        itemBorderRadius: 8,
        itemBg: 'transparent',
        itemSelectedBg: '#EAF3F1',
        itemSelectedColor: '#1F544F',
        itemHoverBg: '#F3F6F5',
        iconSize: 16,
      },
      Card: { paddingLG: 20 },
      Table: { headerBg: '#FAFBFA', headerColor: '#5C6B67', cellPaddingBlock: 14 },
      Tag: { borderRadiusSM: 6 },
      Statistic: { titleFontSize: 13, contentFontSize: 26 },
    },
  }
}

export const BRAND = {
  primary: '#2A6F68',
  primaryHover: '#358C83',
  primaryActive: '#1F544F',
  danger: '#C0392B',
  warning: '#D48806',
  success: '#3F8F5B',
}

/** 评级色：S 深青实心 → D 朱红 */
export const GRADE_COLOR: Record<string, { bg: string; fg: string; border: string }> = {
  S: { bg: '#1F544F', fg: '#FFFFFF', border: '#1F544F' },
  A: { bg: 'rgba(42,111,104,.10)', fg: '#2A6F68', border: '#2A6F68' },
  B: { bg: 'rgba(90,116,138,.10)', fg: '#4E6C82', border: '#8AA0B0' },
  C: { bg: 'rgba(212,136,6,.10)', fg: '#A96605', border: '#D48806' },
  D: { bg: 'rgba(192,57,43,.10)', fg: '#C0392B', border: '#C0392B' },
}