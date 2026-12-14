// 全局第三方库与浏览器对象的类型补充（供 jsconfig.json 的 checkJs 使用）

interface Window {
  // 第三方库（vendor 目录下的 UMD 构建）
  marked: any;
  hljs: any;
  echarts: any;
  DOMPurify: any;
  tailwind: any;
  // 跨模块挂载在 window 上的事件处理函数与共享状态（HTML 内联事件依赖）
  [key: string]: any;
}

// 页面内大量通过 querySelector / getElementById 取元素后直接使用控件属性，
// 这里统一按“表单控件语义”放宽类型，避免为每个调用点重复写类型断言。
interface Element {
  value: any;
  checked: boolean;
  disabled: boolean;
  dataset: any;
  innerText: string;
  style: any;
  options: any;
  placeholder: string;
  selectionStart: number;
  selectionEnd: number;
  _dragInit: any;
  focus(): void;
  createSVGPoint(): any;
  // SVG/DOM 属性赋值时允许直接传数字，运行时会被转换为字符串
  setAttribute(qualifiedName: string, value: any): void;
}

declare const marked: any;
declare const hljs: any;
declare const echarts: any;
declare const DOMPurify: any;
declare const tailwind: any;
declare const renderMathInElement: any;
