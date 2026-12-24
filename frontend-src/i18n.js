/* What the editor says, in the language of whoever put it on the page. */

let translate = (text) => text;

/** `fn(text, values)` turns an English text into another language, `{name}` filled in. */
export const setTranslator = (fn) => {
  if (fn) translate = fn;
};

export const t = (text, values) => translate(text, values);
