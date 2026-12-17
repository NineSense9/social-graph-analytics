import { onBeforeUnmount, onMounted, shallowRef, watch, type Ref } from 'vue'
import * as echarts from 'echarts'
import type { EChartsOption } from 'echarts'
import { theme } from '@/stores/theme'
import { cssVar } from '@/utils/palette'

/**
 * Shared ECharts base styling resolved from the active theme tokens.
 * Merge it into every option so charts share type, axis and tooltip language.
 */
export function chartBase(): EChartsOption {
  const text = cssVar('--text')
  const text2 = cssVar('--text-2')
  const hair = cssVar('--hairline')
  const raised = cssVar('--bg-raised')
  const hairStrong = cssVar('--hairline-strong')
  const font = cssVar('--font')
  return {
    backgroundColor: 'transparent',
    textStyle: { fontFamily: font, color: text2, fontSize: 14 },
    animationDuration: 700,
    animationEasing: 'cubicOut',
    tooltip: {
      backgroundColor: raised,
      borderColor: hairStrong,
      borderWidth: 1,
      padding: [10, 14],
      textStyle: { color: text, fontFamily: font, fontSize: 14 },
      extraCssText: 'border-radius:14px;box-shadow:0 18px 40px rgba(0,0,0,.25);',
    },
    grid: { left: 8, right: 8, top: 28, bottom: 8, containLabel: true },
    legend: { textStyle: { color: text2, fontSize: 14 }, icon: 'circle', itemWidth: 9, itemHeight: 9 },
    xAxis: {
      axisLine: { lineStyle: { color: hair } },
      axisTick: { show: false },
      axisLabel: { color: text2, fontSize: 13 },
      splitLine: { lineStyle: { color: hair } },
    },
    yAxis: {
      axisLine: { show: false },
      axisTick: { show: false },
      axisLabel: { color: text2, fontSize: 13 },
      splitLine: { lineStyle: { color: hair } },
    },
  } as EChartsOption
}

/**
 * Mount an ECharts instance on `el`, re-render on theme change / data change,
 * resize with its container, and dispose on unmount.
 *
 * const el = ref<HTMLDivElement>()
 * const { chart } = useEchart(el, () => ({ ...option }), [someReactiveSource])
 */
export function useEchart(
  el: Ref<HTMLElement | null | undefined>,
  buildOption: () => EChartsOption | null,
  deps: Array<() => unknown> = [],
) {
  const chart = shallowRef<echarts.ECharts | null>(null)
  let ro: ResizeObserver | null = null

  function render() {
    if (!el.value) return
    if (!chart.value) {
      chart.value = echarts.init(el.value, undefined, { renderer: 'canvas' })
    }
    const opt = buildOption()
    if (opt) chart.value.setOption(opt, true)
  }

  onMounted(() => {
    render()
    if (el.value) {
      ro = new ResizeObserver(() => chart.value?.resize())
      ro.observe(el.value)
    }
  })

  watch(theme, () => requestAnimationFrame(render))
  deps.forEach((d) => watch(d, () => render(), { deep: true }))

  onBeforeUnmount(() => {
    ro?.disconnect()
    chart.value?.dispose()
    chart.value = null
  })

  return { chart, render }
}
