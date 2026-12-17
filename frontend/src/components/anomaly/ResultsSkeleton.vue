<template>
  <div class="sk" aria-hidden="true">
    <div class="sk__board">
      <div v-for="i in 4" :key="i" class="tile sk__card">
        <span class="sk__bar" style="width: 52%; height: 18px" />
        <span class="sk__bar" style="width: 30%; height: 12px" />
        <span class="sk__bar" style="width: 86%; height: 12px; margin-top: 16px" />
        <span class="sk__bar" style="width: 44%; height: 52px; margin-top: 24px" />
        <span class="sk__bar" style="width: 100%; height: 14px; margin-top: 16px" />
      </div>
    </div>
    <div class="sk__pair">
      <div v-for="i in 2" :key="i" class="tile sk__chart">
        <span class="sk__bar" style="width: 40%; height: 20px" />
        <span class="sk__bar" style="width: 60%; height: 12px" />
        <span class="sk__block" />
      </div>
    </div>
  </div>
</template>

<style scoped>
.sk {
  display: grid;
  gap: var(--s-4);
}
.sk__board {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: var(--s-4);
}
.sk__pair {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: var(--s-4);
}
.sk__card,
.sk__chart {
  padding: var(--s-5);
  display: flex;
  flex-direction: column;
  gap: 8px;
}
.sk__chart {
  padding: var(--s-6);
}
.sk__bar,
.sk__block {
  display: block;
  border-radius: 8px;
  background: var(--bg-active);
  animation: sk-pulse 1.4s var(--ease) infinite alternate;
}
.sk__block {
  margin-top: var(--s-5);
  height: 260px;
  border-radius: 16px;
}
@keyframes sk-pulse {
  from {
    opacity: 1;
  }
  to {
    opacity: 0.45;
  }
}
@media (max-width: 1100px) {
  .sk__board {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
}
@media (max-width: 1000px) {
  .sk__pair {
    grid-template-columns: 1fr;
  }
}
</style>
