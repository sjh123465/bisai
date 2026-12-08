/**
 * @file 大体积第三方库按需加载（ECharts 约 1 MB，不进首屏）
 * @module core/vendor
 */

let _echartsPromise = null;

/**
 * 按需加载本地 ECharts，重复调用复用同一个 Promise。
 * @returns {Promise<any>} window.echarts
 */
export function ensureEcharts() {
  if (window.echarts) return Promise.resolve(window.echarts);
  if (_echartsPromise) return _echartsPromise;

  const src = new URL('../../vendor/echarts.min.js', import.meta.url).href;
  _echartsPromise = new Promise((resolve, reject) => {
    const script = document.createElement('script');
    script.src = src;
    script.async = true;
    script.onload = () => {
      if (window.echarts) resolve(window.echarts);
      else reject(new Error('ECharts 未就绪'));
    };
    script.onerror = () => {
      _echartsPromise = null; // 允许下次重试
      reject(new Error('ECharts 加载失败'));
    };
    document.head.appendChild(script);
  });
  return _echartsPromise;
}
