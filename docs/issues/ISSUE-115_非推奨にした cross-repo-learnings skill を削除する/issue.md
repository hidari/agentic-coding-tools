---
status: open
---

# chore: 非推奨にした cross-repo-learnings skill を削除する

## 背景

`skills/meta/cross-repo-learnings` は、他のリポジトリで作業したセッションの知見をまとめのファイルに書く skill で、まとめを集約先へ届ける対の hook と組で使っていた (ISSUE-94)。2026-12-20に、集約先の dotfiles で知見の自動収集をやめると決め、hook と受け箱を撤去した (dotfiles の ISSUE-149)。まとめを書いても届く先が無いので、この skill は役目を失った。

すぐには消さず、しばらく非推奨 (廃止予定) にしてから消すと決めた (2026-12-20、ユーザー)。apm でこの skill を入れているリポジトリが、依存を外す時間を取るためである。非推奨にした変更で、SKILL.md の description の頭と本文の頭に非推奨の旨と移行先を書いた。

## タスク

- [x] SKILL.md の description と本文に非推奨 (廃止予定) の旨と移行先を書き、README を再生成する
- [ ] 非推奨にした版をリリースに含める
- [ ] 消す時期をユーザーと決める
- [ ] 利用側の apm.yml にこの skill の依存が残っていないことを確かめる (dotfiles は2026-12-20に外した)
- [ ] `skills/meta/cross-repo-learnings` を消し、README を再生成する

## 関連

- ISSUE-94 (closed): この skill を足した Issue
- dotfiles の ISSUE-149: 知見の自動収集をやめ、受け箱の仕組みを畳むと決めた Issue
