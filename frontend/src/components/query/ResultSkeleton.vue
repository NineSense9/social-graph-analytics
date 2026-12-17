<script setup lang="ts">
/** Subtle loading skeleton for the first query of a panel. */
withDefaults(defineProps<{ variant?: 'chain' | 'rows' | 'bars' }>(), { variant: 'rows' })
</script>

<template>
  <div class="sk" aria-busy="true" aria-label="正在查询">
    <div class="sk__line sk__line--title" />
    <div class="sk__line sk__line--sub" />
    <div v-if="variant === 'chain'" class="sk__chain">
      <template v-for="i in 4" :key="i">
        <div class="sk__card" />
        <div v-if="i < 4" class="sk__link" />
      </template>
    </div>
    <div v-else-if="variant === 'bars'" class="sk__block">
      <div v-for="i in 3" :key="i" class="sk__bar" :style="{ width: `${30 + i * 18}%` }" />
    </div>
    <div v-else class="sk__block">
      <div v-for="i in 3" :key="i" class="sk__chips">
        <div v-for="j in 7 - i" :key="j" class="sk__chip" />
      </div>
    </div>
  </div>
</template>

<style scoped>
.sk {
  display: flex;
  flex-direction: column;
  gap: var(--s-3);
}
.sk__line,
.sk__card,
.sk__link,
.sk__bar,
.sk__chip {
  background: linear-gradient(90deg, var(--bg-raised) 0%, var(--bg-raised-2) 40%, var(--bg-raised) 80%);
  background-size: 240% 100%;
  animation: sk-shimmer 1.6s ease-in-out infinite;
}
:root[data-theme='light'] .sk__line,
:root[data-theme='light'] .sk__card,
:root[data-theme='light'] .sk__link,
:root[data-theme='light'] .sk__bar,
:root[data-theme='light'] .sk__chip {
  background-image: linear-gradient(90deg, var(--bg-inset) 0%, var(--bg-raised) 40%, var(--bg-inset) 80%);
}
.sk__line {
  border-radius: 10px;
}
.sk__line--title {
  width: min(520px, 80%);
  height: 38px;
}
.sk__line--sub {
  width: min(300px, 50%);
  height: 18px;
}
.sk__chain {
  margin-top: var(--s-6);
  display: flex;
  align-items: center;
}
.sk__card {
  width: 196px;
  height: 196px;
  border-radius: var(--r-card);
  flex-shrink: 0;
}
.sk__link {
  width: 120px;
  height: 2px;
  flex-shrink: 0;
}
.sk__block {
  margin-top: var(--s-6);
  display: flex;
  flex-direction: column;
  gap: var(--s-4);
}
.sk__bar {
  height: 44px;
  border-radius: 12px;
}
.sk__chips {
  display: flex;
  gap: var(--s-2);
  flex-wrap: wrap;
}
.sk__chip {
  width: 104px;
  height: 38px;
  border-radius: var(--r-pill);
}
@keyframes sk-shimmer {
  0% {
    background-position: 100% 0;
  }
  100% {
    background-position: -100% 0;
  }
}
</style>
