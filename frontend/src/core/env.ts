/**
 * @file 全局常量与轻量状态（TypeScript 源；编译输出 frontend/js/core/env.js）
 * @module core/env
 */

/** 后端 API 前缀。 */
export const API = '/api';

/** 当前学生 ID：登录用户名，未登录用演示账号（学情数据与登录体系打通）。 */
export function currentStudentId(): string {
  return localStorage.getItem('cm_user') || 'demo_student';
}

// 供 HTML 内联事件与旧脚本使用
Object.assign(window, { API, currentStudentId });
