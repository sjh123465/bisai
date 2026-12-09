/**
 * 知识范围弹层：确认按钮接线与关闭行为
 */
import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { beforeEach, describe, expect, it } from 'vitest';

import { confirmScope } from '../js/features/books.js';

const html = readFileSync(resolve(process.cwd(), 'frontend/index.html'), 'utf8');

describe('知识范围确认按钮', () => {
  beforeEach(() => {
    document.body.innerHTML = '<div id="books-modal" class="modal-overlay"></div>';
  });

  it('index.html 中存在确认按钮并绑定 confirmScope', () => {
    expect(html).toContain('id="books-confirm"');
    expect(html).toContain('确认范围');
    expect(html).toContain('onclick="confirmScope()"');
  });

  it('confirmScope 关闭知识库弹层', () => {
    const modal = document.getElementById('books-modal');
    modal.classList.remove('hidden');

    confirmScope();

    expect(modal.classList.contains('hidden')).toBe(true);
  });

  it('重复确认不抛错', () => {
    confirmScope();
    expect(() => confirmScope()).not.toThrow();
  });
});
