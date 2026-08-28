import type { Config } from 'tailwindcss';
const config: Config = {
  darkMode: 'class',
  content: ['./src/**/*.{ts,tsx}'],
  theme: { extend: { colors: { bg: 'var(--reader-bg)', fg: 'var(--reader-text)' } } },
  plugins: [],
};
export default config;
