# Florence Field Guide

Create a mobile-first React web application using Tailwind CSS and Lucide React icons. This is 'Wayfarer', a premium cultural immersion travel app. Focus on a flawless, native-feeling mobile shell.

1. App Shell & Premium Theme:Constrain the main app to max-w-md, centered horizontally, full viewport height (h-screen), with a subtle border and drop shadow. Implement a refined, elegant light mode theme using 'Terracotta' as the primary accent color (e.g., bg-orange-600, text-orange-700) to evoke Florence, Italy. Use clean sans-serif typography, large rounded corners (rounded-3xl), and 'glassmorphism' (bg-white/80 backdrop-blur-md) for overlays and navigation rather than flat colors.

2. Bottom Navigation System:Create a persistent bottom navigation bar using a frosted glass effect. Include three equally spaced tabs:- Quests (Map icon)- Passport (BookOpen icon)- Trip DNA (User icon)Use React state to route between these views. Active tabs should highlight in the Terracotta accent.

3. Initial Placeholder Views (Florence Context):- Quests View: Add a large header 'Florence Field Guide'. Below it, create a sleek, pill-shaped toggle to switch between 'Map View' and 'Board View'.- Passport View: Add a large header 'Tuscan Field Journal'.- Trip DNA View: Add a large header 'Traveler Profile'.

Do not build complex map, camera, or quest logic yet. Focus entirely on a polished UI, smooth routing, and the premium design system.

This project was built with [Lovable](https://lovable.dev).

## Build with Lovable

Continue developing this project in the [Lovable editor](https://lovable.dev/projects/50f559c3-4452-4ef8-bccf-04a47ceb2dd1).

- **Ship faster**: describe what you want to build and Lovable handles the code.
- **Stay in sync**: every change made in Lovable is committed straight to this repository.
- **Full ownership**: this code is yours. Push to `main` on GitHub and your changes sync back into Lovable, ready for your next prompt.

## Development

Prefer working locally? You need Node.js and npm — [install with nvm](https://github.com/nvm-sh/nvm#installing-and-updating).

```sh
git clone <this-repository-url>
cd <repository-name>
npm i
npm run dev
```
