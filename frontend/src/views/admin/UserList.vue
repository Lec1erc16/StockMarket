<template>
  <div class="admin-users">
    <div class="page-header">
      <h2>用户管理</h2>
      <el-button @click="loadUsers" :loading="loading">
        <el-icon><Refresh /></el-icon> 刷新
      </el-button>
    </div>

    <el-card shadow="never">
      <el-table :data="users" stripe v-loading="loading">
        <el-table-column prop="id" label="ID" width="60" />
        <el-table-column prop="username" label="用户名" width="140" />
        <el-table-column label="角色" width="100">
          <template #default="{ row }">
            <el-tag :type="row.role === 'admin' ? 'warning' : 'info'" size="small">
              {{ row.role === 'admin' ? '管理员' : '用户' }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column label="资金" width="140" align="right">
          <template #default="{ row }">¥{{ formatMoney(row.cash) }}</template>
        </el-table-column>
        <el-table-column label="状态" width="100">
          <template #default="{ row }">
            <el-tag
              :type="row.status === 'ACTIVE' ? 'success' : row.status === 'BANKRUPT' ? 'danger' : 'info'"
              size="small"
            >
              {{ row.status === 'ACTIVE' ? '正常' : row.status === 'BANKRUPT' ? '已破产' : '已注销' }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column label="操作" min-width="200" align="center">
          <template #default="{ row }">
            <el-button size="small" @click="viewPositions(row)">查看持仓</el-button>
            <el-button
              v-if="row.status === 'BANKRUPT'"
              size="small"
              type="warning"
              @click="handleReset(row)"
            >
              重置账户
            </el-button>
            <el-popconfirm
              title="确定要注销该用户吗？"
              confirm-button-text="确定"
              cancel-button-text="取消"
              @confirm="handleDelete(row)"
            >
              <template #reference>
                <el-button size="small" type="danger" :disabled="row.role === 'admin'">
                  注销
                </el-button>
              </template>
            </el-popconfirm>
          </template>
        </el-table-column>
      </el-table>
    </el-card>

    <!-- User positions dialog -->
    <el-dialog v-model="dialogVisible" :title="`${dialogUser?.username} 的持仓`" width="700px">
      <el-table :data="userPositions" stripe size="small" v-loading="positionsLoading">
        <el-table-column prop="code" label="代码" width="100" />
        <el-table-column prop="name" label="名称" width="120" />
        <el-table-column prop="qty" label="数量" width="80" align="right" />
        <el-table-column label="均价" width="100" align="right">
          <template #default="{ row }">{{ formatPrice(row.avg_cost) }}</template>
        </el-table-column>
        <el-table-column label="市值" width="120" align="right">
          <template #default="{ row }">{{ formatMoney(row.market_value) }}</template>
        </el-table-column>
        <el-table-column label="盈亏" width="100" align="right">
          <template #default="{ row }">
            <span :class="row.unrealized_pnl >= 0 ? 'price-up' : 'price-down'">
              {{ formatMoney(row.unrealized_pnl) }}
            </span>
          </template>
        </el-table-column>
      </el-table>
    </el-dialog>
  </div>
</template>

<script setup>
import { ref, onMounted } from 'vue'
import { getUsers, getUserPositions, deleteUser, resetUser } from '@/api/admin'
import { formatMoney, formatPrice } from '@/utils/format'
import { ElMessage } from 'element-plus'

const loading = ref(false)
const users = ref([])
const dialogVisible = ref(false)
const dialogUser = ref(null)
const positionsLoading = ref(false)
const userPositions = ref([])

async function loadUsers() {
  loading.value = true
  try {
    const res = await getUsers()
    users.value = res.data
  } catch (e) {
    console.error(e)
  } finally {
    loading.value = false
  }
}

async function viewPositions(user) {
  dialogUser.value = user
  dialogVisible.value = true
  positionsLoading.value = true
  try {
    const res = await getUserPositions(user.id)
    userPositions.value = res.data
  } catch (e) {
    console.error(e)
  } finally {
    positionsLoading.value = false
  }
}

async function handleDelete(user) {
  try {
    await deleteUser(user.id)
    ElMessage.success('已注销用户')
    loadUsers()
  } catch (e) {
    // handled by interceptor
  }
}

async function handleReset(user) {
  try {
    await resetUser(user.id)
    ElMessage.success('已重置账户')
    loadUsers()
  } catch (e) {
    // handled by interceptor
  }
}

onMounted(() => loadUsers())
</script>
