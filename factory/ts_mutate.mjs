// TypeScript semantic mutation candidates. usage: node ts_mutate.mjs <typescript-module-path> <root> <rel files...>
// prints JSON [{file, op, line, func, start, end, new}] with UTF-8 byte offsets.
import { createRequire } from "node:module";
import { readFileSync } from "node:fs";
import { join } from "node:path";

const [, , tsPath, root, ...files] = process.argv;
const ts = createRequire(import.meta.url)(tsPath);
const K = ts.SyntaxKind;
const out = [];

const CMP = {
  [K.LessThanToken]: ["<", "<="], [K.LessThanEqualsToken]: ["<=", "<"],
  [K.GreaterThanToken]: [">", ">="], [K.GreaterThanEqualsToken]: [">=", ">"],
  [K.EqualsEqualsEqualsToken]: ["===", "!=="], [K.ExclamationEqualsEqualsToken]: ["!==", "==="],
  [K.EqualsEqualsToken]: ["==", "!="], [K.ExclamationEqualsToken]: ["!=", "=="],
};

for (const rel of files) {
  const text = readFileSync(join(root, rel), "utf8");
  const sf = ts.createSourceFile(rel, text, ts.ScriptTarget.Latest, true);
  const bo = (pos) => Buffer.byteLength(text.slice(0, pos), "utf8");
  const funcOf = (n) => {
    const names = [];
    for (let p = n.parent; p; p = p.parent) {
      if ((ts.isFunctionDeclaration(p) || ts.isMethodDeclaration(p) || ts.isClassDeclaration(p) || ts.isGetAccessor(p) || ts.isSetAccessor(p)) && p.name) names.unshift(p.name.getText(sf));
      else if (ts.isVariableDeclaration(p) && p.initializer && (ts.isArrowFunction(p.initializer) || ts.isFunctionExpression(p.initializer))) names.unshift(p.name.getText(sf));
      else if (ts.isPropertyAssignment(p) && p.initializer && (ts.isArrowFunction(p.initializer) || ts.isFunctionExpression(p.initializer))) names.unshift(p.name.getText(sf));
    }
    return names.join(".") || "<module>";
  };
  const add = (n, op, s, e, nw) => {
    const line = sf.getLineAndCharacterOfPosition(s).line + 1;
    out.push({ file: rel, op, line, func: funcOf(n), start: bo(s), end: bo(e), new: nw });
  };
  const oneLine = (n) => sf.getLineAndCharacterOfPosition(n.getStart(sf)).line === sf.getLineAndCharacterOfPosition(n.getEnd()).line;
  const isStr = (n) => ts.isStringLiteralLike(n) || ts.isTemplateExpression(n);
  const inType = (n) => { for (let p = n.parent; p; p = p.parent) if (ts.isTypeNode(p) || ts.isInterfaceDeclaration(p) || ts.isTypeAliasDeclaration(p)) return true; return false; };

  const visit = (n) => {
    if (inType(n)) return;
    if (ts.isBinaryExpression(n)) {
      const t = n.operatorToken, k = t.kind;
      if (CMP[k]) { const [o, nw] = CMP[k]; add(n, `cmp:${o}->${nw}`, t.getStart(sf), t.getEnd(), nw); }
      else if (k === K.AmpersandAmpersandToken) add(n, "bool:&&->||", t.getStart(sf), t.getEnd(), "||");
      else if (k === K.BarBarToken) add(n, "bool:||->&&", t.getStart(sf), t.getEnd(), "&&");
      else if ((k === K.PlusToken || k === K.MinusToken) && !isStr(n.left) && !isStr(n.right))
        add(n, `arith:${k === K.PlusToken ? "+->-" : "-->+"}`, t.getStart(sf), t.getEnd(), k === K.PlusToken ? "-" : "+");
    } else if (ts.isPrefixUnaryExpression(n) && n.operator === K.ExclamationToken && oneLine(n)) {
      add(n, "not:remove", n.getStart(sf), n.operand.getStart(sf), "");
    } else if ((ts.isIfStatement(n) || ts.isWhileStatement(n)) && oneLine(n.expression)) {
      const e = n.expression; if (!(ts.isPrefixUnaryExpression(e) && e.operator === K.ExclamationToken))
        add(n, "cond:negate-if", e.getStart(sf), e.getEnd(), `!(${e.getText(sf)})`);
    } else if (ts.isConditionalExpression(n) && oneLine(n.condition)) {
      const e = n.condition; add(n, "cond:negate-ternary", e.getStart(sf), e.getEnd(), `!(${e.getText(sf)})`);
    } else if (ts.isNumericLiteral(n) && /^\d+$/.test(n.text) && n.parent &&
      ((ts.isBinaryExpression(n.parent) && CMP[n.parent.operatorToken.kind]) || ts.isElementAccessExpression(n.parent))) {
      const v = Number(n.text); add(n, "const:+1", n.getStart(sf), n.getEnd(), String(v + 1));
      if (v > 0) add(n, "const:-1", n.getStart(sf), n.getEnd(), String(v - 1));
    } else if ((n.kind === K.TrueKeyword || n.kind === K.FalseKeyword) && n.parent && (ts.isReturnStatement(n.parent) || ts.isPropertyAssignment(n.parent) || ts.isArrowFunction(n.parent))) {
      add(n, `bool-const:${n.kind === K.TrueKeyword}`, n.getStart(sf), n.getEnd(), n.kind === K.TrueKeyword ? "false" : "true");
    } else if (ts.isReturnStatement(n) && n.expression && oneLine(n.expression) && n.expression.kind !== K.UndefinedKeyword &&
      !(ts.isIdentifier(n.expression) && n.expression.text === "undefined")) {
      add(n, "return:undefined", n.expression.getStart(sf), n.expression.getEnd(), "undefined");
    }
    ts.forEachChild(n, visit);
  };
  visit(sf);
}
// drop edits that do not produce parseable code
const bad = new Set();
const bySrc = new Map();
for (const m of out) { (bySrc.get(m.file) ?? bySrc.set(m.file, []).get(m.file)).push(m); }
for (const [file, ms] of bySrc) {
  const buf = readFileSync(join(root, file));
  for (const m of ms) {
    const src = Buffer.concat([buf.subarray(0, m.start), Buffer.from(m.new), buf.subarray(m.end)]).toString("utf8");
    const sf2 = ts.createSourceFile(file, src, ts.ScriptTarget.Latest, false);
    if (sf2.parseDiagnostics && sf2.parseDiagnostics.length) bad.add(m);
  }
}
process.stdout.write(JSON.stringify(out.filter((m) => !bad.has(m))));
