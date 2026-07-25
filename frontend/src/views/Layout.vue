<template>
  <el-container class="layout-container">
    <el-aside :width="isCollapse ? '64px' : '220px'" class="layout-aside">
      <div class="logo" @click="isCollapse = !isCollapse">
        <el-icon :size="24" color="#409eff"><TrendCharts /></el-icon>
        <span v-show="!isCollapse" class="logo-text">StockMarket</span>
      </div>
      <el-menu
        :default-active="activeMenu"
        :collapse="isCollapse"
        router
        background-color="#001529"
        text-color="#ffffffb3"
        active-text-color="#409eff"
        class="sidebar-menu"
      >
        <el-menu-item index="/market">
          <el-icon><DataLine /></el-icon>
          <template #title>行情中心</template>
        </el-menu-item>
        <el-menu-item index="/trade">
          <el-icon><ShoppingCart /></el-icon>
          <template #title>交易</template>
        </el-menu-item>
        <el-menu-item index="/positions">
          <el-icon><Goods /></el-icon>
          <template #title>持仓</template>
        </el-menu-item>
        <el-menu-item index="/assets">
          <el-icon><Wallet /></el-icon>
          <template #title>资产</template>
        </el-menu-item>
        <el-menu-item index="/orders">
          <el-icon><Document /></el-icon>
          <template #title>交易记录</template>
        </el-menu-item>

        <template v-if="authStore.isAdmin">
          <el-divider style="border-color: #ffffff20; margin: 10px 0" />
          <el-menu-item-group>
            <template #title>
              <span style="color: #ffffff50; font-size: 12px" v-show="!isCollapse">管理员</span>
            </template>
          </el-menu-item-group>
          <el-menu-item index="/admin/users">
            <el-icon><User /></el-icon>
            <template #title>用户管理</template>
          </el-menu-item>
          <el-menu-item index="/admin/trades">
            <el-icon><List /></el-icon>
            <template #title>全市场流水</template>
          </el-menu-item>
          <el-menu-item index="/admin/config">
            <el-icon><Setting /></el-icon>
            <template #title>系统配置</template>
          </el-menu-item>
        </template>
      </el-menu>
    </el-aside>

    <el-container>
      <el-header class="layout-header">
        <div class="header-left">
          <el-icon
            class="collapse-btn"
            @click="isCollapse = !isCollapse"
          >
            <Fold v-if="!isCollapse" />
            <Expand v-else />
          </el-icon>
          <span class="page-title">{{ route.meta.title || '行情中心' }}</span>
        </div>
        <div class="header-right">
          <el-tag v-if="marketStore.connected" type="success" size="small" effect="dark">
            行情已连接
          </el-tag>
          <el-tag v-else type="danger" size="small" effect="dark">
            行情未连接
          </el-tag>

          <el-dropdown trigger="click" @command="handleCommand">
            <div class="user-info">
              <el-icon><UserFilled /></el-icon>
              <span>{{ authStore.user?.username }}</span>
              <el-tag v-if="authStore.isAdmin" type="warning" size="small">管理员</el-tag>
            </div>
            <template #dropdown>
              <el-dropdown-menu>
                <el-dropdown-item disabled>
                  <span style="color: #909399">可用资金: ¥{{ formatMoney(authStore.user?.cash) }}</span>
                </el-dropdown-item>
                <el-dropdown-item divided command="logout">
                  <el-icon><SwitchButton /></el-icon>退出登录
                </el-dropdown-item>
              </el-dropdown-menu>
            </template>
          </el-dropdown>
        </div>
      </el-header>

      <el-main class="layout-main">
        <router-view v-slot="{ Component }">
          <transition name="fade" mode="out-in">
            <component :is="Component" />
          </transition>
        </router-view>
      </el-main>
    </el-container>
  </el-container>
</template>

<script setup>
import { ref, computed, onMounted, onUnmounted } from 'vue'
import { useRoute } from 'vue-router'
import { useAuthStore } from '@/stores/auth'
import { useMarketStore } from '@/stores/market'
import { connectMarket, disconnectMarket } from '@/ws/market'
import { connectAccount, disconnectAccount } from '@/ws/account'
import { getStocks } from '@/api/stock'
import { formatMoney } from '@/utils/format'

const route = useRoute()
const authStore = useAuthStore()
const marketStore = useMarketStore()
const isCollapse = ref(false)

const activeMenu = computed(() => {
  const path = route.path
  if (path.startsWith('/stock/')) return '/market'
  return path
})

function handleCommand(cmd) {
  if (cmd === 'logout') {
    disconnectMarket()
    disconnectAccount()
    authStore.logout()
  }
}

onMounted(async () => {
  try {
    const res = await getStocks()
    marketStore.updateStocks(res.data)
  } catch (e) {
    console.error('加载股票列表失败', e)
  }
  connectMarket()
  connectAccount()
})

onUnmounted(() => {
  disconnectMarket()
  disconnectAccount()
})
</script>

<style scoped lang="scss">
.layout-container {
  height: 100vh;
}

.layout-aside {
  background: #001529;
  transition: width 0.3s;
  overflow: hidden;

  .logo {
    height: 60px;
    display: flex;
    align-items: center;
    justify-content: center;
    gap: 10px;
    cursor: pointer;
    border-bottom: 1px solid #ffffff10;

    .logo-text {
      color: #fff;
      font-size: 18px;
      font-weight: 700;
      white-space: nowrap;
    }
  }
}

.sidebar-menu {
  border-right: none;
  :deep(.el-menu-item) {
    &:hover {
      background-color: #ffffff10 !important;
    }
    &.is-active {
      background-color: #409eff30 !important;
    }
  }
}

.layout-header {
  background: #fff;
  display: flex;
  align-items: center;
  justify-content: space-between;
  box-shadow: 0 1px 4px rgba(0, 0, 0, 0.08);
  padding: 0 20px;
  z-index: 10;

  .header-left {
    display: flex;
    align-items: center;
    gap: 12px;

    .collapse-btn {
      font-size: 20px;
      cursor: pointer;
      color: #606266;
      &:hover { color: #409eff; }
    }

    .page-title {
      font-size: 17px;
      font-weight: 600;
      color: #303133;
    }
  }

  .header-right {
    display: flex;
    align-items: center;
    gap: 16px;

    .user-info {
      display: flex;
      align-items: center;
      gap: 6px;
      cursor: pointer;
      color: #606266;
      &:hover { color: #409eff; }
    }
  }
}

.layout-main {
  background: #f0f2f5;
  overflow-y: auto;
}

.fade-enter-active,
.fade-leave-active {
  transition: opacity 0.2s ease;
}
.fade-enter-from,
.fade-leave-to {
  opacity: 0;
}
</style>
