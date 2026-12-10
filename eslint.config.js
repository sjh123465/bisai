// ESLint 扁平配置：前端为零构建 ES Modules，按浏览器环境检查
import globals from "globals";

export default [
  {
    ignores: ["frontend/vendor/**", "node_modules/**", "frontend/js/**/*.min.js", "frontend/src/**"],
  },
  {
    files: ["frontend/js/**/*.js"],
    languageOptions: {
      ecmaVersion: 2022,
      sourceType: "module",
      globals: {
        ...globals.browser,
        // vendor 目录中的 UMD 全局库
        marked: "readonly",
        hljs: "readonly",
        echarts: "readonly",
        DOMPurify: "readonly",
        tailwind: "readonly",
      },
    },
    rules: {
      "no-unused-vars": ["error", { args: "none", caughtErrors: "none" }],
      "no-undef": "error",
      "no-redeclare": "error",
      "no-unreachable": "error",
      "no-constant-condition": ["error", { checkLoops: false }],
      eqeqeq: ["error", "smart"],
    },
  },
];
