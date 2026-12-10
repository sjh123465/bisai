/**
 * @file 知识范围选择（专业 / 我的书架）
 * @module core/knowledgeScope
 *
 * 选择结果保存在当前账号的 localStorage；请求时随对话发送：
 * - majors：勾选的专业 ID 列表（cs / math / physics / econ），可多选
 * - books ：当前勾选的用户书籍（book_ids）
 * 旧版本只保存 builtin 布尔值，读取时自动迁移为默认专业 cs。
 */

export interface KnowledgeScope {
  majors: string[];
  books: string[];
}

export interface KnowledgeSourcePayload {
  majors: string[];
  knowledge_sources: string[];
  book_ids: string[];
}

const PREFIX = 'cm_knowledge_scope:';
const DEFAULT_MAJORS = ['cs'];

function _user(): string {
  return localStorage.getItem('cm_user') || 'guest';
}

function _key(): string {
  return PREFIX + _user();
}

/** 读取当前账号的知识范围；默认只开计算机科学。 */
export function getKnowledgeScope(): KnowledgeScope {
  try {
    const raw = localStorage.getItem(_key());
    if (raw) {
      const s = (JSON.parse(raw) || {}) as {
        majors?: unknown;
        books?: unknown;
        builtin?: unknown;
      };
      let majors: string[] | null = Array.isArray(s.majors)
        ? [...new Set((s.majors as unknown[]).filter((x): x is string => typeof x === 'string' && x.length > 0))]
        : null;
      // 旧版本：{ builtin: bool, books: [] }
      if (majors === null) majors = s.builtin === false ? [] : [...DEFAULT_MAJORS];
      const books = Array.isArray(s.books)
        ? [...new Set((s.books as unknown[]).filter((x): x is string => typeof x === 'string' && x.length > 0))]
        : [];
      if (!majors.length && books.length === 0) majors = [...DEFAULT_MAJORS];
      return { majors, books };
    }
  } catch {
    /* ignore broken local data */
  }
  return { majors: [...DEFAULT_MAJORS], books: [] };
}

/** 保存知识范围；不允许专业与书籍都为空。 */
export function saveKnowledgeScope(scope: Partial<KnowledgeScope>): KnowledgeScope {
  const majors = [...new Set((scope.majors || []).filter(Boolean))];
  const books = [...new Set((scope.books || []).filter(Boolean))];
  const clean: KnowledgeScope = { majors, books };
  if (clean.majors.length === 0 && books.length === 0) clean.majors = [...DEFAULT_MAJORS];
  localStorage.setItem(_key(), JSON.stringify(clean));
  return clean;
}

/** 构造 /api/chat 需要的知识范围字段。 */
export function knowledgeSourcePayload(): KnowledgeSourcePayload {
  const s = getKnowledgeScope();
  return {
    majors: s.majors.length ? s.majors : [...DEFAULT_MAJORS],
    // 书籍作为附加知识源；专业范围由 majors 字段表达
    knowledge_sources: s.books.length ? ['books'] : [],
    book_ids: s.books,
  };
}

/** 书籍被删除/尚不可用时，从选择中剔除。 */
export function pruneKnowledgeScope(readyBookIds: string[]): KnowledgeScope {
  const s = getKnowledgeScope();
  const ready = new Set(readyBookIds || []);
  return saveKnowledgeScope({ majors: s.majors, books: s.books.filter((id) => ready.has(id)) });
}

export function removeBookFromScope(bookId: string): KnowledgeScope {
  const s = getKnowledgeScope();
  return saveKnowledgeScope({ majors: s.majors, books: s.books.filter((id) => id !== bookId) });
}
