#!/usr/bin/env node
// Imprime las notas de la release para un tag `vX.Y.Z`.
//
// Uso: node scripts/release-notes.mjs v1.7.0 > release-notes.md
//
// Busca, en este orden (rutas relativas a la raíz del repo):
//   1. docs/RELEASE_NOTES_X.Y.Z.md
//   2. docs/RELEASE_NOTES_X.Y.md        (solo si la versión es X.Y.0)
//   3. La sección `## [X.Y.Z]` de CHANGELOG.md (formato Keep a Changelog)
//   4. Nada: no imprime nada y el workflow usa las notas que genera GitHub.
//
// Al archivo de notas se le quita el título `# …` inicial, porque la release
// ya lleva su propio título.

import { existsSync, readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const ROOT = join(dirname(fileURLToPath(import.meta.url)), "..");

const tag = process.argv[2];
const match = /^v?(\d+)\.(\d+)\.(\d+)([-+][0-9A-Za-z.+-]+)?$/.exec(tag ?? "");
if (!match) {
  console.error(`Uso: node scripts/release-notes.mjs vX.Y.Z (recibido: ${tag ?? "nada"})`);
  process.exit(1);
}
const [, major, minor, patch, suffix = ""] = match;
const version = `${major}.${minor}.${patch}${suffix}`;

function read(rel) {
  const path = join(ROOT, rel);
  return existsSync(path) ? readFileSync(path, "utf8").replace(/^﻿/, "").replace(/\r\n?/g, "\n") : null;
}

// Quita el primer título de nivel 1 si es lo primero que aparece.
function stripTitle(text) {
  return text.replace(/^\s*# [^\n]*\n?/, "");
}

// Extrae el cuerpo de `## [X.Y.Z]` (o `## X.Y.Z`, con o sin `v`, con fecha
// detrás) hasta el siguiente `## `, sin las referencias de enlaces finales.
function changelogSection(text, ver) {
  const esc = ver.replace(/[.+]/g, "\\$&");
  const heading = new RegExp(`^## +\\[?v?${esc}\\]?(?:[ \\t]|$)`);
  const lines = text.split("\n");
  const start = lines.findIndex((l) => heading.test(l));
  if (start === -1) return "";
  const body = [];
  for (const line of lines.slice(start + 1)) {
    if (/^## /.test(line) || /^\[[^\]]+\]:\s*\S/.test(line)) break;
    body.push(line);
  }
  return body.join("\n");
}

const candidates = [`docs/RELEASE_NOTES_${version}.md`];
if (patch === "0" && !suffix) candidates.push(`docs/RELEASE_NOTES_${major}.${minor}.md`);

let notes = "";
for (const rel of candidates) {
  const text = read(rel);
  if (text !== null && stripTitle(text).trim()) {
    notes = stripTitle(text);
    break;
  }
}
if (!notes.trim()) {
  const changelog = read("CHANGELOG.md");
  if (changelog) notes = changelogSection(changelog, version);
}

notes = notes.trim();
if (notes) process.stdout.write(`${notes}\n`);
