/** @type {import('tailwindcss').Config} */
module.exports = {
  content: [
    './core/templates/**/*.html',
    './static/**/*.js',
    './staticfiles/**/*.js',
  ],
  safelist: [
    'navbar', 'navbar-start', 'navbar-center', 'navbar-end',
    'hero', 'hero-content', 
    'btn', 'btn-primary', 'btn-secondary', 'btn-ghost', 'btn-sm', 'btn-error',
    'card', 'card-body', 'card-title', 'card-actions', 'card-header',
    'stat', 'stat-title', 'stat-value', 'stat-figure',
    'alert', 'alert-success', 'alert-error', 'alert-warning', 'alert-info',
  ],
  theme: {
    extend: {},
  },
  plugins: [
    require('daisyui'),
    require('@tailwindcss/typography'),
  ],
  daisyui: {
    themes: [
      {
        light: {
          "primary": "#6366f1",
          "primary-content": "#ffffff", 
          "secondary": "#8b5cf6",
          "secondary-content": "#ffffff",
          "accent": "#06b6d4",
          "accent-content": "#ffffff",
          "neutral": "#374151",
          "neutral-content": "#ffffff",
          "base-100": "#ffffff",
          "base-200": "#f9fafb",
          "base-300": "#f3f4f6", 
          "base-content": "#111827",
          "info": "#3b82f6",
          "info-content": "#ffffff",
          "success": "#10b981",
          "success-content": "#ffffff",
          "warning": "#f59e0b", 
          "warning-content": "#ffffff",
          "error": "#ef4444",
          "error-content": "#ffffff",
        },
      },
    ],
  },
}