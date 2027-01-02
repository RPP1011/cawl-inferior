# Can Cawl use game rules from Wikipedia?

This control complements the [four game generation tests](../game_generation/README.md). It uses all passages from each of four actual Simple English Wikipedia articles. Tic-tac-toe appears in both experiments. The four titles were selected after checking the local index. This is a small diagnostic of where requests stop.

We used the [November 2023 passage index](../../docs/wikipedia.md) with Cawl's [optional dictionary](../../docs/resources.md) and the same model source as revision `86282e4`. The [results](results.json) include the questions, ranked titles, article links, passage counts, content hashes, calls and plans.

| Game | Rank of game article in top five | Answer to “How do you play …?” | Full article supplied via tool | Actions learned |
|---|---:|---|---:|---:|
| Tic-tac-toe | Absent | Joshua | 2 passages | 0 |
| Nim | 1 | If | 2 passages | 0 |
| Rock–paper–scissors | 2 | Minimax | 6 passages | 0 |
| Go Fish | 2 | Stanton | 3 passages | 0 |

We tested four paths for each game in separate sessions.

1. **Request with search available.** All four requests for playable Python games went to chat. Cawl requested clarification and issued no calls.
2. **Question first.** The host submitted the rules question to Cawl's factoid reader. For tic-tac-toe its top passage concerned the film *WarGames*. Even when the correct Nim article ranked first, the answer was a single word. The reader staged `wiki_evidence` and the subsequent creation request still asked for clarification.
3. **Explicit search with a known title.** We supplied the exact title in a separate search request. The host returned all article passages in order through Cawl's tool protocol. For all four calls, `discover` accepted the text. The raw reader recognized no repeated short relations, and the world contained zero registered actions and zero action models. Asking again to make the game reached the chat query in every case.
4. **Full text in the request.** Including the same article directly in the text produced `clarify-long` four times. No Python was emitted on any path.

The explicit search removes title ranking as a possible explanation for that path. It also shows why better search alone would leave the problem unsolved. A tool result ends the call. Its observation does not reconstruct a transition such as taking counters from a pile and switching turns, or resume a pending Python generation plan.

## Reproduce

Install the linked index and dictionary. Run from the repository root.

```sh
python3 -BS tools/wiki_games.py > /tmp/wiki-games.json
cmp /tmp/wiki-games.json benchmarks/wiki-games/results.json
```

The [runner](../../tools/wiki_games.py) reads the local database without network access. [Simple English Wikipedia contributors](../../docs/wikipedia.md#source-credits) supply the articles. The individual article URLs are in the results.
