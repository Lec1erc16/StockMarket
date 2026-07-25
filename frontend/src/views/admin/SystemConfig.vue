<template>
  <div class="admin-config">
    <div class="page-header">
      <h2>系统配置</h2>
      <div>
        <el-button type="primary" @click="saveConfig" :loading="saving">保存配置</el-button>
        <el-button @click="loadConfig" :loading="loading">
          <el-icon><Refresh /></el-icon> 刷新
        </el-button>
      </div>
    </div>

    <el-row :gutter="20">
      <el-col :span="12">
        <el-card shadow="never">
          <template #header><span>交易参数</span></template>
          <el-form :model="config" label-width="140px" v-loading="loading">
            <el-form-item label="初始资金">
              <el-input v-model="config.init_cash" />
            </el-form-item>
            <el-form-item label="破产阈值">
              <el-input v-model="config.bankrupt_threshold" />
              <div class="form-tip">占初始资金比例 (如 0.50 = 50%)</div>
            </el-form-item>
            <el-form-item label="佣金率">
              <el-input v-model="config.commission_rate" />
            </el-form-item>
            <el-form-item label="最低佣金">
              <el-input v-model="config.commission_min" />
            </el-form-item>
            <el-form-item label="印花税率">
              <el-input v-model="config.stamp_duty" />
            </el-form-item>
            <el-form-item label="涨跌停幅度">
              <el-input v-model="config.daily_limit" />
              <div class="form-tip">如 0.10 = ±10%</div>
            </el-form-item>
            <el-form-item label="时间倍速">
              <el-input v-model="config.time_speed" />
              <div class="form-tip">1 分钟 = N 个交易日</div>
            </el-form-item>
          </el-form>
        </el-card>
      </el-col>

      <el-col :span="12">
        <el-card shadow="never">
          <template #header>
            <div style="display: flex; justify-content: space-between; align-items: center">
              <span>行情控制</span>
              <el-tag type="info" size="small">v1.0</el-tag>
            </div>
          </template>
          <el-form label-width="100px">
            <el-form-item label="行情操作">
              <el-button-group>
                <el-button @click="controlMarket('start')" type="primary">启动</el-button>
                <el-button @click="controlMarket('pause')" type="warning">暂停</el-button>
                <el-button @click="controlMarket('resume')" type="success">继续</el-button>
                <el-button @click="controlMarket('step')" type="info">单步</el-button>
              </el-button-group>
            </el-form-item>
          </el-form>

          <el-divider />

          <el-card shadow="never" style="background: #fafafa">
            <template #header>
              <div style="display: flex; justify-content: space-between; align-items: center">
                <span style="color: #909399">v2.0 负债参数（预留）</span>
                <el-tag type="info" size="small">预留</el-tag>
              </div>
            </template>
            <el-form :model="config" label-width="140px">
              <el-form-item label="最高杠杆">
                <el-input v-model="config.max_leverage" disabled />
              </el-form-item>
              <el-form-item label="强平线">
                <el-input v-model="config.margin_call_line" disabled />
              </el-form-item>
              <el-form-item label="融资利率">
                <el-input v-model="config.finance_rate" disabled />
              </el-form-item>
              <el-form-item label="融券利率">
                <el-input v-model="config.short_rate" disabled />
              </el-form-item>
              <el-form-item label="负债功能开关">
                <el-input v-model="config.margin_enabled_global" disabled />
              </el-form-item>
            </el-form>
          </el-card>
        </el-card>
      </el-col>
    </el-row>
  </div>
</template>

<script setup>
import { ref, reactive, onMounted } from 'vue'
import { getConfig, updateConfig, controlMarket as controlMarketApi } from '@/api/admin'
import { ElMessage } from 'element-plus'

const loading = ref(false)
const saving = ref(false)

const config = reactive({
  init_cash: '1000000',
  bankrupt_threshold: '0.50',
  commission_rate: '0.0003',
  commission_min: '5',
  stamp_duty: '0.0005',
  daily_limit: '0.10',
  time_speed: '60',
  max_leverage: '2.0',
  margin_call_line: '1.10',
  finance_rate: '0.06',
  short_rate: '0.08',
  margin_enabled_global: '0'
})

async function loadConfig() {
  loading.value = true
  try {
    const res = await getConfig()
    const data = res.data
    if (Array.isArray(data)) {
      data.forEach(item => {
        if (item.key in config) {
          config[item.key] = item.value
        }
      })
    } else if (typeof data === 'object') {
      Object.keys(data).forEach(key => {
        if (key in config) {
          config[key] = data[key]
        }
      })
    }
  } catch (e) {
    console.error(e)
  } finally {
    loading.value = false
  }
}

const V1_KEYS = [
  'init_cash', 'bankrupt_threshold', 'commission_rate', 'commission_min',
  'stamp_duty', 'daily_limit', 'time_speed'
]

async function saveConfig() {
  saving.value = true
  try {
    const payload = {}
    for (const k of V1_KEYS) { payload[k] = config[k] }
    await updateConfig(payload)
    ElMessage.success('配置已保存')
  } catch (e) {
    // handled by interceptor
  } finally {
    saving.value = false
  }
}

async function controlMarket(action) {
  try {
    await controlMarketApi(action)
    ElMessage.success(`行情操作: ${action} 执行成功`)
  } catch (e) {
    // handled by interceptor
  }
}

onMounted(() => loadConfig())
</script>

<style scoped lang="scss">
.form-tip {
  font-size: 12px;
  color: #909399;
  margin-top: 4px;
}
</style>
