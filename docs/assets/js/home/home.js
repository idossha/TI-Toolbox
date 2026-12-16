// Starts the home page's live parts. Each stands alone: where one cannot run, its still picture and
// its text remain.
import { startOpening } from './opening.js';
import { startSearch } from './search.js';
import { startStory } from './story.js';

const part = (id) => document.getElementById(id);

startOpening(part('opening'), part('beat')).catch((error) => {
  console.warn('The opening stays a still picture.', error);
  part('beat').classList.add('is-missing');
});
startSearch(part('search'));
startStory(part('story'));
