;;; lune-mode.el --- Lune を Emacs で書いて評価する  -*- lexical-binding: t; -*-

;; Copyright (c) 2026 Hiroshi Koide
;; SPDX-License-Identifier: MIT
;; Version: 0.1.0
;; Package-Requires: ((emacs "27.1"))
;; Keywords: languages, processes

;;; Commentary:

;; 設定 (~/.emacs.d/init.el):
;;
;;   (load "/path/to/lune-lang/editors/emacs/lune-mode.el")
;;   (setq lune-language "ja")   ; 診断を日本語にする場合
;;
;; .lune ファイルを開くと lune-mode になる。
;;
;;   C-c C-r  リージョンを評価
;;   C-c C-c  カーソル位置のトップレベルの宣言・式を評価 (リージョンがあればそれを)
;;   C-c C-n  カーソル位置の宣言・式を評価して次へ進む (デモで 1 つずつ見せるとき)
;;   C-c C-b  バッファ全体を評価
;;   C-c C-t  カーソル位置の名前を :thunks で見る
;;   C-c C-k  評価を中断
;;   C-c C-z  REPL へ移動
;;
;; 評価はすべて 1 つの REPL (*lune*) で行い、束縛は残る。REPL は複数行の入力を
;; 「1 行目が : = -> で終わる」ときだけ受け付け、空行で閉じる。そこで 1 行目の
;; 末尾にコメント `#:' を足し、途中の空行を `#' に替えて送る。行番号はずれない。
;; 続けて並ぶ宣言は 1 つの入力にまとめるので、ファイルと同じく前方参照ができる。

;;; Code:

(require 'comint)
(require 'subr-x)

(defgroup lune nil "プログラミング言語 Lune。" :group 'languages)

(defconst lune--root
  (when-let ((file (or load-file-name buffer-file-name)))
    (expand-file-name "../../" (file-name-directory (file-truename file))))
  "このファイルが入っている Lune のリポジトリ。")

(defcustom lune-program
  (let ((bin (and lune--root (expand-file-name "bin/lune" lune--root))))
    (if (and bin (file-executable-p bin)) bin "lune"))
  "lune コマンド。" :type 'string)

(defcustom lune-language nil
  "診断の言語。nil なら環境変数 LUNE_LANG に従う。"
  :type '(choice (const :tag "LUNE_LANG に従う" nil) (const "ja") (const "en")))

(defcustom lune-indent-offset 4 "字下げの幅。" :type 'integer :safe #'integerp)

;;;; 編集

(defconst lune--declaration-regexp
  (concat (regexp-opt '("module" "import" "let" "strict" "var" "def" "type" "record"
                        "class" "interface" "public" "private" "protected" "internal"
                        "static" "abstract" "final" "override")
                      t)
          "\\_>"))

(defconst lune--font-lock-keywords
  `((,(concat "\\_<"
              (regexp-opt '("module" "import" "as" "let" "strict" "var" "def" "fn" "type"
                            "record" "class" "interface" "extends" "implements" "if" "elif"
                            "else" "then" "match" "while" "for" "in" "try" "catch" "finally"
                            "raise" "throw" "throws" "lazy" "force" "seq" "deepForce"
                            "public" "private" "protected" "internal" "static" "abstract"
                            "final" "override" "new" "this" "super" "init")
                          t)
              "\\_>")
     . font-lock-keyword-face)
    ("\\_<\\(?:true\\|false\\|null\\)\\_>" . font-lock-constant-face)
    ("\\_<def\\s-+\\(\\(?:\\sw\\|\\s_\\)+\\)" 1 font-lock-function-name-face)
    ("\\_<\\(?:let\\|var\\)\\s-+\\(\\(?:\\sw\\|\\s_\\)+\\)" 1 font-lock-variable-name-face)
    ("\\_<[[:upper:]]\\(?:\\sw\\|\\s_\\)*" . font-lock-type-face)))

(defvar lune-mode-syntax-table
  (let ((table (make-syntax-table)))
    (modify-syntax-entry ?# "<" table)
    (modify-syntax-entry ?\n ">" table)
    (modify-syntax-entry ?_ "_" table)
    (modify-syntax-entry ?\" "\"" table)
    (modify-syntax-entry ?' "\"" table)
    (dolist (char (string-to-list "+-*/%<>=|&!?@:."))
      (modify-syntax-entry char "." table))
    table))

(defun lune--syntax-propertize (start end)
  "START から END までの ### ... ### をブロックコメントにする。"
  (goto-char start)
  (while (search-forward "###" end t)
    (let* ((beg (match-beginning 0))
           (state (save-excursion (syntax-ppss beg)))
           (in-block (eq (nth 7 state) 'syntax-table)))
      (unless (or (nth 3 state) (and (nth 4 state) (not in-block)))
        (let ((pos (if in-block (+ beg 2) beg)))
          (put-text-property pos (1+ pos) 'syntax-table (string-to-syntax "!")))))))

(defun lune-indent-line ()
  "前の行に合わせて字下げする。続けて打つと 1 段ずつ浅くする。"
  (interactive)
  (let* ((column
          (if (and (eq this-command last-command) (> (current-indentation) 0))
              (* lune-indent-offset (/ (1- (current-indentation)) lune-indent-offset))
            (save-excursion
              (beginning-of-line)
              (if (not (re-search-backward "[^ \t\n]" nil t))
                  0
                (+ (current-indentation)
                   (progn (beginning-of-line)
                          (if (looking-at ".*\\(?:[:=]\\|->\\)[ \t]*\\(?:#.*\\)?$")
                              lune-indent-offset
                            0)))))))
         (from-end (- (point-max) (point))))
    (indent-line-to column)
    (when (> (- (point-max) from-end) (point))
      (goto-char (- (point-max) from-end)))))

(defvar lune-mode-map
  (let ((map (make-sparse-keymap)))
    (define-key map (kbd "C-c C-r") #'lune-eval-region)
    (define-key map (kbd "C-c C-c") #'lune-eval-dwim)
    (define-key map (kbd "C-c C-n") #'lune-eval-and-next)
    (define-key map (kbd "C-c C-b") #'lune-eval-buffer)
    (define-key map (kbd "C-c C-t") #'lune-thunks)
    (define-key map (kbd "C-c C-k") #'lune-interrupt)
    (define-key map (kbd "C-c C-z") #'lune-repl)
    map))

;;;###autoload
(define-derived-mode lune-mode prog-mode "Lune"
  "Lune のソースを編集し、REPL で評価するモード。

\\{lune-mode-map}"
  (setq-local comment-start "# "
              comment-start-skip "#+[ \t]*"
              indent-tabs-mode nil      ; 字下げのタブは LXL0004
              electric-indent-inhibit t ; 字下げに意味があるので既存の行は動かさない
              indent-line-function #'lune-indent-line
              indent-region-function #'ignore
              syntax-propertize-function #'lune--syntax-propertize
              parse-sexp-lookup-properties t
              font-lock-defaults '(lune--font-lock-keywords)))

;;;###autoload
(add-to-list 'auto-mode-alist '("\\.lune\\'" . lune-mode))

;;;; REPL

(defvar-local lune--busy nil "REPL がプロンプトを出すのを待っているなら non-nil。")
(defvar-local lune--queue nil "評価を待っている入力。")
(defvar-local lune--skip 0 "読み捨てる継続プロンプトの残り文字数。")
(defvar-local lune--interrupted nil "中断を要求したら、それ以降の出力。")
(defvar-local lune--echo nil "ソースからの評価なら、これまでの出力。")

(defun lune--wants-more-p (line)
  "LINE のあとに REPL が続きの行を待つなら non-nil (repl.py の wants_more)。"
  (string-match-p "\\(?:[:=]\\|->\\)[ \t]*\\'" line))

(defun lune--encode (input)
  "INPUT を REPL に 1 つの入力として渡す文字列にする。"
  (let ((lines (split-string (string-trim-right input) "\n")))
    (if (and (null (cdr lines)) (not (lune--wants-more-p (car lines))))
        (concat (car lines) "\n")
      (concat (car lines)
              (unless (lune--wants-more-p (car lines)) " #:")
              "\n"
              (mapconcat (lambda (line) (if (string-blank-p line) "#\n" (concat line "\n")))
                         (cdr lines) "")
              "\n"))))

(defun lune--send (proc input)
  "PROC に INPUT を送る。`comint-input-sender' として使う。"
  (let ((text (lune--encode input)))
    (setq lune--busy t
          ;; 空行で閉じる入力では、1 行ごとに "... " が返る。
          lune--skip (if (string-suffix-p "\n\n" text)
                         (* 4 (length (split-string text "\n" t)))
                       0))
    (process-send-string proc text)))

(defun lune--preoutput (output)
  "継続プロンプトと中断時の traceback を OUTPUT から除く。"
  (let ((skip (min lune--skip (length output))))
    (setq lune--skip (- lune--skip skip)
          output (substring output skip)))
  (when lune--interrupted
    ;; プロンプトが戻るまでためる。戻らずに終了したら traceback なので捨てる。
    (setq lune--interrupted (concat lune--interrupted output)
          output "")
    (when (string-match-p "\\(?:\\`\\|\n\\)lune> \\'" lune--interrupted)
      (setq output lune--interrupted
            lune--interrupted nil)))
  (when lune--echo
    (setq lune--echo (concat lune--echo output)))
  output)

(defun lune--output (_output)
  "プロンプトが出ていたら、次の入力に進む。"
  (when (save-excursion
          (goto-char (process-mark (get-buffer-process (current-buffer))))
          (forward-line 0)
          (looking-at-p "lune> "))
    (run-at-time 0 nil #'lune--ready (current-buffer))))

(defun lune--next ()
  "待っている入力を 1 つ送る。"
  (unless lune--echo (setq lune--echo ""))
  (lune--submit (pop lune--queue)))

(defun lune--ready (buffer)
  "BUFFER の REPL に次の入力を送る。なければ結果を知らせる。"
  (when (buffer-live-p buffer)
    (with-current-buffer buffer
      (setq lune--busy nil)
      (cond
       (lune--queue (lune--next))
       (lune--echo
        (let ((lines (split-string (replace-regexp-in-string "^lune> " "" lune--echo)
                                   "\n" t)))
          (setq lune--echo nil)
          ;; REPL が見えていれば、同じものをエコーエリアには出さない。
          (when (and lines (not (get-buffer-window buffer)))
            (message "%s" (string-join
                           (append (seq-take lines 8) (and (nthcdr 8 lines) '("…")))
                           "\n")))))))))

(defun lune--submit (input)
  "REPL バッファに INPUT を打ち込んで送る。書きかけの入力は残す。"
  (let* ((start (process-mark (get-buffer-process (current-buffer))))
         (draft (delete-and-extract-region start (point-max))))
    (goto-char (point-max))
    (insert input)
    (comint-send-input)
    (save-excursion (goto-char (point-max)) (insert draft))
    (goto-char (point-max))
    (dolist (window (get-buffer-window-list nil nil t))
      (set-window-point window (point-max)))))

(defun lune-repl-return ()
  "入力を評価する。ブロックの途中なら改行し、空行で閉じる。"
  (interactive)
  (let* ((proc (or (get-buffer-process (current-buffer))
                   (user-error "REPL は終了しています (M-x lune-restart)")))
         (input (if (< (point) (process-mark proc))
                    ""
                  (buffer-substring-no-properties (process-mark proc) (point-max))))
         (lines (split-string input "\n")))
    (cond
     (lune--busy (user-error "評価中です (C-c C-c で中断)"))
     ((and (or (cdr lines) (lune--wants-more-p (car lines)))
           (not (string-blank-p (car (last lines)))))
      (goto-char (point-max))
      (insert "\n" (make-string lune-indent-offset ?\s)))
     (t (comint-send-input)))))

(defvar lune-repl-mode-map
  (let ((map (make-sparse-keymap)))
    (define-key map (kbd "RET") #'lune-repl-return)
    (define-key map (kbd "C-c C-c") #'lune-interrupt)
    (define-key map (kbd "C-c C-k") #'lune-interrupt)
    (define-key map (kbd "C-c C-t") #'lune-thunks)
    map))

(define-derived-mode lune-repl-mode comint-mode "Lune REPL"
  "Lune の REPL。"
  :syntax-table lune-mode-syntax-table
  (setq-local comint-prompt-regexp "^lune> "
              comint-prompt-read-only t
              comint-input-sender #'lune--send
              indent-tabs-mode nil
              font-lock-defaults
              '((("^error\\(?:\\[[A-Z]+[0-9]+\\]\\)?" . font-lock-warning-face)
                 ("^warning\\(?:\\[[A-Z]+[0-9]+\\]\\)?" . font-lock-warning-face)
                 ("^ *\\(?:|\\|[0-9]+ |\\) +\\(\\^+.*\\)" 1 font-lock-warning-face)
                 ("^ *= \\(?:hint\\|help\\|note\\):" . font-lock-doc-face))
                t))
  (add-hook 'comint-preoutput-filter-functions #'lune--preoutput nil t)
  (add-hook 'comint-output-filter-functions #'lune--output nil t))

(defun lune--environment ()
  "REPL の環境変数。
Dock から起動した Emacs の PATH では古い python3 が見つかることがあるので、
3.10 未満なら Homebrew などの場所を先に探す。"
  (let ((env (append '("PYTHONUTF8=1")
                     (and lune-language (list (concat "LUNE_LANG=" lune-language)))
                     process-environment)))
    (if (eq 0 (ignore-errors
                (call-process "python3" nil nil nil "-c"
                              "import sys; sys.exit(sys.version_info < (3, 10))")))
        env
      (cons (concat "PATH="
                    (string-join
                     (append '("/opt/homebrew/bin" "/usr/local/bin")
                             (and lune--root (list (expand-file-name ".venv/bin" lune--root)))
                             (list (getenv "PATH")))
                     path-separator))
            env))))

(defun lune--start ()
  "REPL を (なければ) 起動してバッファを返す。"
  (let ((directory default-directory)
        (buffer (get-buffer-create "*lune*")))
    (unless (comint-check-proc buffer)
      (with-current-buffer buffer
        (unless (derived-mode-p 'lune-repl-mode)
          (lune-repl-mode))
        ;; import は REPL の作業ディレクトリから探される。
        (setq default-directory directory
              lune--busy t lune--queue nil lune--skip 0 lune--interrupted nil lune--echo nil)
        (goto-char (point-max))
        (let ((process-environment (lune--environment))
              (process-connection-type nil)) ; pty だと長い行が切れる
          (comint-exec buffer "lune" lune-program nil '("--repl")))
        (set-process-coding-system (get-buffer-process buffer) 'utf-8 'utf-8)
        (set-process-query-on-exit-flag (get-buffer-process buffer) nil)
        (set-process-sentinel (get-buffer-process buffer) #'lune--sentinel)))
    buffer))

(defun lune--sentinel (proc event)
  "PROC が終わったことを EVENT とともに記す。中断で終わったなら起動し直す。"
  (when (buffer-live-p (process-buffer proc))
    (with-current-buffer (process-buffer proc)
      (let ((interrupted lune--interrupted)
            (inhibit-read-only t))
        (setq lune--busy nil lune--queue nil lune--echo nil lune--interrupted nil)
        (goto-char (point-max))
        (insert (if interrupted
                    "\n;; 中断しました。REPL を起動し直したので、定義は評価し直してください。\n"
                  (format "\n;; lune: %s" event)))
        (set-marker (process-mark proc) (point))
        (when interrupted
          (lune--start)
          (message "中断しました。定義は評価し直してください"))))))

;;;###autoload
(defun lune-repl ()
  "Lune の REPL へ移る。なければ起動する。"
  (interactive)
  (pop-to-buffer (lune--start)))

(defun lune-restart ()
  "REPL を起動し直し、束縛をすべて捨てる。"
  (interactive)
  (when-let ((proc (get-buffer-process "*lune*")))
    (set-process-sentinel proc #'ignore)
    (delete-process proc))
  (display-buffer (lune--start)))

(defun lune-interrupt ()
  "実行中の評価を中断する。束縛は残る。
0.1.0 までの Lune の REPL は中断すると終了するので、そのときは起動し直す。"
  (interactive)
  (let ((buffer (get-buffer "*lune*")))
    (if (not (and buffer (get-buffer-process buffer) (buffer-local-value 'lune--busy buffer)))
        (message "評価中ではありません")
      (with-current-buffer buffer
        (setq lune--queue nil lune--interrupted "")
        (interrupt-process (get-buffer-process buffer))))))

;;;; 評価

(defun lune--chunk-start-p ()
  "行頭にいて、そこから新しい宣言か式が始まるなら non-nil。"
  (and (not (looking-at "[ \t\n#]\\|[])}|]\\|\\(?:elif\\|else\\|catch\\|finally\\)\\_>"))
       (let ((state (save-excursion (syntax-ppss))))
         (not (or (> (nth 0 state) 0) (nth 8 state))))))

(defun lune--chunks ()
  "バッファのトップレベルの宣言と式の範囲を (始点 . 終点) のリストで返す。"
  (save-excursion
    (goto-char (point-min))
    (let (chunks)
      (while (progn (forward-comment (buffer-size)) (not (eobp)))
        (let ((start (line-beginning-position)))
          (forward-line 1)
          (while (not (or (eobp) (lune--chunk-start-p)))
            (forward-line 1))
          (save-excursion
            (forward-comment (- (buffer-size)))
            (push (cons start (line-end-position)) chunks))))
      (nreverse chunks))))

(defun lune--inputs (text)
  "TEXT を REPL への入力に分ける。続けて並ぶ宣言は 1 つにまとめる。"
  (with-temp-buffer
    (insert text)
    (delay-mode-hooks (lune-mode))
    ;; 字下げされた部分だけが選ばれていたら、左端にそろえる。
    (goto-char (point-min))
    (skip-chars-forward " \t\n")
    (let ((indent (current-indentation)))
      (when (> indent 0)
        (indent-rigidly (line-beginning-position) (point-max) (- indent))))
    (let (inputs start end)
      (dolist (chunk (lune--chunks))
        (let ((declaration (progn (goto-char (car chunk))
                                  (looking-at-p lune--declaration-regexp))))
          (when (and start (not declaration))
            (push (buffer-substring-no-properties start end) inputs)
            (setq start nil))
          (if declaration
              (setq start (or start (car chunk)) end (cdr chunk))
            (push (buffer-substring-no-properties (car chunk) (cdr chunk)) inputs))))
      (when start
        (push (buffer-substring-no-properties start end) inputs))
      (nreverse inputs))))

(defun lune--eval (text)
  "TEXT を REPL で評価する。結果は *lune* に、それが見えなければエコーエリアに出す。"
  (let ((inputs (or (lune--inputs text) (user-error "評価するものがありません")))
        (buffer (lune--start)))
    (display-buffer buffer)
    (with-current-buffer buffer
      (setq lune--queue (append lune--queue inputs))
      (unless lune--busy (lune--next)))))

(defun lune-eval-region (start end)
  "START から END までを評価する。"
  (interactive "r")
  (save-excursion
    (goto-char start)
    (skip-chars-backward " \t")
    (when (bolp) (setq start (point))))
  (lune--eval (buffer-substring-no-properties start end))
  (deactivate-mark))

(defun lune-eval-buffer ()
  "バッファ全体を評価する。"
  (interactive)
  (lune--eval (buffer-substring-no-properties (point-min) (point-max))))

(defun lune-eval-dwim ()
  "リージョンがあればそれを、なければカーソル位置の宣言か式を評価する。"
  (interactive)
  (if (use-region-p)
      (lune-eval-region (region-beginning) (region-end))
    (let* ((chunks (lune--chunks))
           (chunk (or (seq-find (lambda (c) (<= (point) (cdr c))) chunks)
                      (car (last chunks))
                      (user-error "評価するものがありません"))))
      (lune--eval (buffer-substring-no-properties (car chunk) (cdr chunk))))))

(defun lune-eval-and-next ()
  "カーソル位置の宣言か式を評価し、次の宣言か式へ進む。"
  (interactive)
  (let* ((chunks (seq-drop-while (lambda (c) (> (point) (cdr c))) (lune--chunks)))
         (chunk (or (car chunks) (user-error "この先に評価するものはありません"))))
    (lune--eval (buffer-substring-no-properties (car chunk) (cdr chunk)))
    (goto-char (if (cdr chunks) (car (cadr chunks)) (point-max)))))

(defun lune-thunks (name)
  "NAME がどこまで評価されたかを :thunks で見る。"
  (interactive (list (or (thing-at-point 'symbol t) (read-string ":thunks "))))
  (lune--eval (concat ":thunks " (substring-no-properties name))))

(provide 'lune-mode)
;;; lune-mode.el ends here
