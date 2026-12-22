#!/bin/sh
# Compila o helper de vídeo nativo e o analisador de testes com o swiftc do sistema.
# Uso: gravador-macos/build.sh /caminho/absoluto/FORA/da/arvore
# Os binários nunca são gerados dentro da cópia inventariada (iniciar.py recusaria arquivos extras).
set -eu
DESTINO=${1:?informe um diretório de saída absoluto fora da árvore}
RAIZ=$(cd "$(dirname "$0")/.." && pwd -P)
case "$DESTINO" in /*) ;; *) echo "destino deve ser absoluto" >&2; exit 2;; esac
PAI=$(cd "$(dirname "$DESTINO")" && pwd -P)
case "$PAI/$(basename "$DESTINO")/" in "$RAIZ"/*) echo "destino dentro da árvore inventariada: recusado" >&2; exit 2;; esac
mkdir -p "$DESTINO"
DESTINO=$(cd "$DESTINO" && pwd -P)
for alvo in GravadorSCK AnalisarMOV; do
  /usr/bin/swiftc -O -swift-version 5 -o "$DESTINO/$alvo.novo" "$(dirname "$0")/Sources/$alvo/main.swift"
  chmod 0755 "$DESTINO/$alvo.novo"
  mv "$DESTINO/$alvo.novo" "$DESTINO/$alvo"
  echo "ok: $DESTINO/$alvo $(/usr/bin/shasum -a 256 "$DESTINO/$alvo" | cut -c1-16)"
done
