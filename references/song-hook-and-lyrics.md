# Song, hook, and lyric timing

## Finding the song

What the reference set actually uses: soft romantic Hindi film songs from the 90s–2000s, plus current
cute-romantic trend audio. Titles observed: Dil Dooba · Paidal Chal Raha Hun · Paidal Chal Rahi Hun ·
Mere Rang Mein · Nazar Lag Jayegi · Bairi Piya · Paaro · Tu Aisi Kyu Hai · Hey Bhagwan · Payal · Maine
Tujhko Dekha.

Search patterns that work (free sources):
- Instagram Reels audio page of a similar creator → "use audio" → note the song name.
- YouTube search: `<song name> lyrics` and `<song name> slowed reverb` — the slowed version is what most
  reels use.
- Trending audio lists: Spotify/YouTube "Trending India", or the Reels audio chart in the Instagram app.
- Free/cleared audio if the reel will be monetized: YouTube Audio Library (filter "Romantic"), Pixabay
  Music, Free Music Archive. Same tempo range, same softness.

## Choosing the hook (the 20-second test)

Take the song, listen once, and mark the phrase you could hum with no context. It must pass all four:
1. 4–6 short lines, each 2–6 words.
2. One emotional verb the drawing can act out (dekha, chala, mil, kho, jaa).
3. The melody lifts inside the window (that lift is your biggest visual hit).
4. No rap section, no long instrumental intro.

Cut from 1–2 s before the vocal enters to the end of the phrase. 15–20 s. Fade nothing; cut on the beat.

## Timing the words

Do it by hand, it takes 3 minutes and it is the difference between "edit" and "captions":

1. Play the hook at 0.5× and write the start time of every syllable group you will show.
2. Group the words the way a person sings them: "maine tujhko / dekha" is two lines, not five.
3. A line appears 40–80 ms **after** its first syllable and disappears 60–120 ms **before** the next line.
4. Hero word: pick the word the singer stresses; that one gets the big size and can arrive one beat later.
5. Sanity check: read your timings back against the audio once, out loud, before rendering.

Store as `lyrics.txt`:
```
0.30|3.10|Maine tujhko|dekha
3.10|5.20|aur|kho gaya
```
`start|end|hero|rest` — the tool splits `hero` big and `rest` small. Leave `rest` empty for a one-word line.
