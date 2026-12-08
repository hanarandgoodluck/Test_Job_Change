import { create } from 'zustand'
import { persist } from 'zustand/middleware'

interface UiState {
  dark: boolean
  toggleDark: () => void
  setDark: (v: boolean) => void
}

export const useUiStore = create<UiState>()(
  persist(
    (set) => ({
      dark: false,
      toggleDark: () => set((s) => ({ dark: !s.dark })),
      setDark: (v) => set({ dark: v }),
    }),
    { name: 'zeqi-ui' },
  ),
)