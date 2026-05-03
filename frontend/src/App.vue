<template>
  <div v-if="!isLoggedIn" class="login-shell">
    <section class="login-card">
      <div class="login-copy">
        <p class="eyebrow">Secure Access</p>
        <h1>题库系统登录</h1>
        <p class="muted">部署到公网服务器后，先登录再进入刷题界面，原有做题记录仍然保留在服务器数据库中。</p>
      </div>
      <div class="login-form">
        <label>
          <span>账号</span>
          <input v-model.trim="loginForm.username" type="text" placeholder="请输入账号" @keyup.enter="login" />
        </label>
        <label>
          <span>密码</span>
          <input v-model="loginForm.password" type="password" placeholder="请输入密码" @keyup.enter="login" />
        </label>
        <p v-if="loginError" class="login-error">{{ loginError }}</p>
        <button class="primary-btn login-btn" :disabled="loggingIn" @click="login">
          {{ loggingIn ? '登录中...' : '进入系统' }}
        </button>
      </div>
    </section>
  </div>

  <div v-else class="app-shell">
    <aside class="sidebar" :class="{ open: sidebarOpen }">
      <div class="sidebar-top">
        <div>
          <p class="eyebrow">Night Study</p>
          <h1>刷题系统</h1>
        </div>
        <button class="icon-btn mobile-only" @click="sidebarOpen = false">×</button>
      </div>

      <section class="panel">
        <p class="panel-title">练习模式</p>
        <div class="mode-list">
          <button
            v-for="mode in modeOptions"
            :key="mode.id"
            class="mode-item"
            :class="{ active: practiceMode === mode.id }"
            @click="changeMode(mode.id)"
          >
            <span>{{ mode.label }}</span>
            <small>{{ mode.tip }}</small>
          </button>
        </div>
      </section>

      <section class="panel">
        <p class="panel-title">学习统计</p>
        <div class="stat-row"><span>总题数</span><strong>{{ stats.total_questions }}</strong></div>
        <div class="stat-row"><span>已作答</span><strong>{{ stats.answered }}</strong></div>
        <div class="stat-row"><span>答对</span><strong class="success">{{ stats.correct }}</strong></div>
        <div class="stat-row"><span>错题数</span><strong class="danger">{{ stats.wrong_count }}</strong></div>
        <div class="stat-row"><span>正确率</span><strong>{{ stats.accuracy }}%</strong></div>
        <div class="stat-row"><span>今日答题</span><strong class="accent">{{ stats.today_count }}</strong></div>
      </section>

      <section class="panel">
        <p class="panel-title">学习进度</p>
        <p class="muted">{{ savedProgressText }}</p>
        <div class="stack-actions">
          <button class="secondary-btn" @click="resumeProgress">继续上次进度</button>
          <button class="secondary-btn" @click="showAnswerCard = true">答题卡</button>
          <button class="secondary-btn" @click="openWrongBook">错题本</button>
          <button class="secondary-btn" @click="openPdfManager">题库管理</button>
          <button class="secondary-btn" @click="showAiConfig = true">AI 配置</button>
          <p class="muted">当前 AI：{{ activeAiProviderLabel }}</p>
          <div class="quick-ai-list">
            <button
              v-for="provider in configuredAiProviders"
              :key="provider.id"
              class="quick-ai-btn"
              :class="{ active: activeAiProvider === provider.id }"
              @click="switchAiProvider(provider.id)"
            >
              {{ provider.label }}
            </button>
          </div>
          <label class="checkbox-row toggle-row">
            <input v-model="autoNextOnCorrect" type="checkbox" />
            <span>答对后自动下一题</span>
          </label>
          <p class="muted">当前账号：{{ loginUsername }}</p>
          <button class="ghost-btn" @click="logout">退出登录</button>
          <button class="ghost-btn" @click="clearStudyProgress">清除位置记录</button>
          <button class="danger-btn" @click="clearAllRecords">清除做题记录</button>
        </div>
      </section>
    </aside>

    <div class="mobile-header">
      <button class="icon-btn" @click="sidebarOpen = true">☰</button>
      <div>
        <p class="eyebrow">Dark Mode</p>
        <h2>在线刷题</h2>
      </div>
      <button class="icon-btn" @click="showAnswerCard = true">#</button>
    </div>

    <div class="overlay" :class="{ active: sidebarOpen }" @click="sidebarOpen = false"></div>

    <main class="content">
      <div v-if="loading" class="empty-state">正在加载题目...</div>

      <div v-else-if="!stats.total_questions" class="empty-state">
        <p>当前还没有题目数据，请先上传 PDF 题库。</p>
        <button class="primary-btn" @click="openPdfManager">上传 PDF 题库</button>
      </div>

      <div v-else-if="practiceMode === 'wrong' && questions.length === 0" class="empty-state">
        <p>当前没有错题，可以先去顺序练习做题。</p>
      </div>

      <template v-else>
        <section class="panel top-rail compact-nav">
          <div class="jump-box rail-jump">
            <input
              v-model="jumpToPage"
              type="number"
              :min="1"
              :max="jumpInputMax"
              placeholder="题号"
              @keyup.enter="jumpToQuestion"
            />
            <button class="primary-btn small nav-go" @click="jumpToQuestion">跳转</button>
          </div>
        </section>

        <section class="hero-card">
          <div>
            <p class="eyebrow">Study Flow</p>
            <p class="muted">快捷键：A/B/C/D 选项，Enter 提交，左右方向键切题，Esc 关闭弹窗。</p>
          </div>
        </section>

        <section v-if="practiceMode === 'wrong' && questions.length" class="panel exam-panel">
          <div class="exam-actions">
            <button class="secondary-btn" @click="reshuffleWrongQuestions">随机打乱重做</button>
          </div>
        </section>

        <section v-if="practiceMode === 'exam' && questions.length" class="panel exam-panel">
          <div class="exam-summary">
            <div class="stat-row"><span>考试题量</span><strong>{{ currentQuestionCount }}</strong></div>
            <div class="stat-row"><span>已完成</span><strong>{{ examAnsweredCount }}</strong></div>
            <div class="stat-row"><span>当前得分</span><strong class="success">{{ examScore }}</strong></div>
            <div class="stat-row"><span>完成进度</span><strong>{{ examProgressText }}</strong></div>
          </div>
          <div class="exam-actions">
            <button class="secondary-btn" @click="restartExam">重新考试</button>
          </div>
          <div v-if="isExamCompleted" class="exam-finished">
            本次考试已完成，得分 {{ examScore }} / {{ currentQuestionCount }}
          </div>
          <div v-if="isExamCompleted && examWrongQuestions.length" class="exam-wrong-list">
            <p class="panel-title">本次考试错题</p>
            <div class="wrong-list">
              <div v-for="item in examWrongQuestions" :key="item.id" class="wrong-item">
                <div class="wrong-top">
                  <strong>第 {{ item.number }} 题</strong>
                  <span>原题号 {{ item.id }}</span>
                </div>
                <p class="wrong-question">{{ item.question }}</p>
                <p>你的答案：<span class="danger">{{ item.user_answer }}</span></p>
                <p>正确答案：<span class="success">{{ item.correct_answer }}</span></p>
                <button class="secondary-btn small" @click="goToQuestionId(item.id)">查看这题</button>
              </div>
            </div>
          </div>
        </section>

        <article v-if="currentQuestion" class="question-card">
          <div class="question-head">
            <div>
              <p class="eyebrow">Question {{ currentQuestion.id }}</p>
              <h3>第 {{ currentQuestionNumber }} / {{ currentQuestionCount }} 题</h3>
              <p v-if="practiceMode !== 'normal'" class="muted">题库原题号：第 {{ currentQuestion.id }} 题</p>
            </div>
            <span class="question-state" :class="questionStateClass(currentQuestion)">
              {{ questionStateText(currentQuestion) }}
            </span>
          </div>

          <div class="question-text">{{ currentQuestion.question }}</div>

          <div v-if="currentQuestion.images?.length" class="question-images">
            <div v-for="img in currentQuestion.images" :key="img" class="image-card">
              <img
                v-if="!imageLoadErrors[img]"
                :src="getImageUrl(img)"
                :alt="img"
                class="question-image"
                @error="handleImageError(img)"
              />
              <div v-else class="image-fallback">
                <p>图片加载失败</p>
                <small>{{ img }}</small>
              </div>
            </div>
          </div>

          <div v-if="!optionEntries.length" class="warn-box">这题没有识别出完整选项，建议先跳过。</div>

          <div class="options">
            <button
              v-for="[key, option] in optionEntries"
              :key="key"
              class="option-item"
              :class="optionClass(key)"
              @click="selectOption(key)"
            >
              <span class="option-key">{{ key }}</span>
              <span class="option-text">{{ option }}</span>
            </button>
          </div>

          <div class="actions">
            <button v-if="!showResult" class="primary-btn" :disabled="!userAnswer" @click="submitAnswer">提交答案</button>
            <button v-if="showResult" class="secondary-btn" :disabled="aiAnalysisLoading" @click="requestAiAnalysis(false)">
              {{ aiAnalysisLoading ? '生成中...' : 'AI讲解' }}
            </button>
            <button v-if="showResult" class="ghost-btn" :disabled="aiAnalysisLoading" @click="requestAiAnalysis(true)">重新生成</button>
          </div>

          <div class="ai-switch-bar">
            <span class="muted">当前 AI：{{ activeAiProviderLabel }}</span>
            <div class="quick-ai-list">
              <button
                v-for="provider in configuredAiProviders"
                :key="provider.id"
                class="quick-ai-btn"
                :class="{ active: activeAiProvider === provider.id }"
                @click="switchAiProvider(provider.id)"
              >
                {{ provider.label }}
              </button>
            </div>
          </div>

          <div class="bottom-nav">
            <button class="secondary-btn nav-btn" :disabled="isFirstQuestion" @click="prevQuestion">上一题</button>
            <button class="secondary-btn nav-btn" :disabled="isLastQuestion" @click="nextQuestion">下一题</button>
          </div>

          <div v-if="showResult" class="result-box" :class="isCorrect ? 'result-correct' : 'result-wrong'">
            <p class="result-title">{{ isCorrect ? '回答正确' : '回答错误' }}</p>
            <p>正确答案：<strong>{{ currentQuestion.correct_answer }}</strong></p>
            <p v-if="currentQuestion.user_answer">你的答案：<strong>{{ currentQuestion.user_answer }}</strong></p>
            <div v-if="analysis" class="analysis-box">
              <p class="panel-title">题库解析</p>
              <p>{{ analysis }}</p>
            </div>
          </div>

          <div v-if="aiAnalysis" class="ai-analysis-box">
            <div class="ai-analysis-head">
              <div>
                <p class="panel-title">AI讲解</p>
                <p class="muted small-text">
                  {{ aiAnalysisMeta.cached ? '已命中缓存' : '本次实时生成' }}
                  <span v-if="aiAnalysisMeta.updated_at"> · {{ aiAnalysisMeta.updated_at }}</span>
                </p>
              </div>
              <span class="provider-tag">{{ activeAiProviderLabel }}</span>
            </div>
            <div class="markdown-body" v-html="renderMarkdown(aiAnalysis)"></div>
          </div>
        </article>
      </template>
    </main>

    <div v-if="showWrongBook" class="modal-overlay" @click="showWrongBook = false">
      <div class="modal large" @click.stop>
        <div class="modal-header">
          <h3>错题本</h3>
          <button class="icon-btn" @click="showWrongBook = false">×</button>
        </div>
        <div class="modal-body">
          <div v-if="!wrongAnswers.length" class="empty-state small-state">还没有错题记录。</div>
          <div v-else class="wrong-list">
            <div v-for="item in wrongAnswers" :key="item.question_id" class="wrong-item">
              <div class="wrong-top">
                <strong>第 {{ item.question_id }} 题</strong>
                <span>错了 {{ item.wrong_count }} 次</span>
              </div>
              <p class="wrong-question">{{ item.question }}</p>
              <p>你的答案：<span class="danger">{{ item.user_selected }}</span></p>
              <p>正确答案：<span class="success">{{ item.correct_answer }}</span></p>
              <button class="secondary-btn small" @click="goToWrongQuestion(item.question_id)">去重做</button>
            </div>
          </div>
        </div>
      </div>
    </div>

    <div v-if="showAnswerCard" class="modal-overlay" @click="showAnswerCard = false">
      <div class="modal" @click.stop>
        <div class="modal-header">
          <h3>答题卡</h3>
          <button class="icon-btn" @click="showAnswerCard = false">×</button>
        </div>
        <div class="modal-body">
          <p class="muted">点击题号可快速跳转。</p>
          <div class="answer-grid">
            <button
              v-for="number in answerCardNumbers"
              :key="number"
              class="answer-cell"
              :class="getAnswerCardClass(number)"
              @click="goToQuestionId(number)"
            >
              {{ number }}
            </button>
          </div>
        </div>
      </div>
    </div>

    <div v-if="showAiConfig" class="modal-overlay" @click="showAiConfig = false">
      <div class="modal large" @click.stop>
        <div class="modal-header">
          <h3>AI 配置</h3>
          <button class="icon-btn" @click="showAiConfig = false">×</button>
        </div>
        <div class="modal-body">
          <div class="provider-tabs">
            <button
              v-for="provider in aiProviderOptions"
              :key="provider.id"
              class="provider-tab"
              :class="{ active: activeAiProvider === provider.id }"
              @click="activeAiProvider = provider.id"
            >
              {{ provider.label }}
            </button>
          </div>

          <div class="ai-config-card">
            <div class="stat-row">
              <span>当前提供商</span>
              <strong>{{ activeAiProviderLabel }}</strong>
            </div>
            <div class="form-grid">
              <label>
                <span>API Key</span>
                <input v-model="aiForms[activeAiProvider].api_key" type="password" placeholder="请输入 API Key" />
              </label>
              <label>
                <span>Base URL</span>
                <input v-model="aiForms[activeAiProvider].base_url" type="text" placeholder="接口地址" />
              </label>
              <label>
                <span>模型名称</span>
                <input v-model="aiForms[activeAiProvider].model_name" type="text" placeholder="例如 deepseek-chat" />
              </label>
              <label class="checkbox-row">
                <input v-model="aiForms[activeAiProvider].enabled" type="checkbox" />
                <span>启用这个提供商</span>
              </label>
            </div>
            <p class="muted">已保存 Key：{{ aiForms[activeAiProvider].masked_api_key || '未设置' }}</p>
            <div class="hero-actions">
              <button class="primary-btn" :disabled="aiConfigSaving" @click="saveAiConfig">
                {{ aiConfigSaving ? '保存中...' : '保存配置' }}
              </button>
              <button class="secondary-btn" :disabled="aiConfigTesting" @click="testAiConfig">
                {{ aiConfigTesting ? '测试中...' : '测试配置' }}
              </button>
              <button class="secondary-btn" @click="loadAiConfigs">刷新配置</button>
            </div>
          </div>
        </div>
      </div>
    </div>

    <div v-if="showPdfManager" class="modal-overlay" @click="showPdfManager = false">
      <div class="modal large" @click.stop>
        <div class="modal-header">
          <h3>题库管理</h3>
          <button class="icon-btn" @click="showPdfManager = false">×</button>
        </div>
        <div class="modal-body">
          <div class="ai-config-card pdf-manager-card">
            <div class="stat-row">
              <span>当前题库</span>
              <strong>{{ pdfLibrary.current_name || '未配置' }}</strong>
            </div>
            <p class="muted">配置文件：{{ pdfLibrary.config_path || '未读取' }}</p>
            <p class="muted">当前 PDF：{{ pdfLibrary.current_pdf || '未设置' }}</p>
            <label>
              <span>选择 PDF 文件</span>
              <input type="file" accept=".pdf,application/pdf" @change="handlePdfFileChange" />
            </label>
            <p class="muted">待上传文件：{{ selectedPdfName || '未选择文件' }}</p>
            <div class="hero-actions">
              <button class="primary-btn" :disabled="pdfParseLoading" @click="parseSelectedPdf">
                {{ pdfParseLoading ? '上传解析中...' : '上传并切换题库' }}
              </button>
              <button class="secondary-btn" :disabled="pdfManagerLoading" @click="loadPdfLibrary">
                {{ pdfManagerLoading ? '刷新中...' : '刷新当前状态' }}
              </button>
            </div>
          </div>
        </div>
      </div>
    </div>
  </div>
</template>

<script>
import axios from 'axios'

const API_BASE = '/api'
const AUTH_TOKEN_KEY = 'questionBankAuthToken'
const AUTH_USER_KEY = 'questionBankAuthUser'

const applyAuthToken = token => {
  if (token) {
    axios.defaults.headers.common.Authorization = `Bearer ${token}`
    return
  }
  delete axios.defaults.headers.common.Authorization
}

const emptyAiForm = provider => ({
  provider,
  api_key: '',
  base_url: '',
  model_name: '',
  enabled: true,
  masked_api_key: null
})

const MODE_PROGRESS_KEY = 'modeProgressMap'
const EXAM_SESSION_KEY = 'examSessionState'
const EXAM_QUESTION_COUNT = 100

const readModeProgressMap = () => {
  try {
    const raw = localStorage.getItem(MODE_PROGRESS_KEY)
    return raw ? JSON.parse(raw) : {}
  } catch (error) {
    return {}
  }
}

const readExamSessionState = () => {
  try {
    const raw = localStorage.getItem(EXAM_SESSION_KEY)
    const parsed = raw ? JSON.parse(raw) : null
    if (!parsed || typeof parsed !== 'object') {
      return { seed: null, answers: {} }
    }
    return {
      seed: parsed.seed || null,
      answers: parsed.answers && typeof parsed.answers === 'object' ? parsed.answers : {}
    }
  } catch (error) {
    return { seed: null, answers: {} }
  }
}

const shuffleBySeed = (items, seed) => {
  const list = [...items]
  let state = Number(seed) || Date.now()
  for (let i = list.length - 1; i > 0; i -= 1) {
    state = (state * 1664525 + 1013904223) % 4294967296
    const index = state % (i + 1)
    ;[list[i], list[index]] = [list[index], list[i]]
  }
  return list
}

const escapeHtml = value =>
  String(value)
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#39;')

const renderInlineMarkdown = value => {
  let html = escapeHtml(value)
  html = html.replace(/`([^`]+)`/g, '<code>$1</code>')
  html = html.replace(/\*\*([^*]+)\*\*/g, '<strong>$1</strong>')
  html = html.replace(/\*([^*]+)\*/g, '<em>$1</em>')
  return html
}

export default {
  name: 'App',
  data() {
    return {
      authToken: localStorage.getItem(AUTH_TOKEN_KEY) || '',
      loginUsername: localStorage.getItem(AUTH_USER_KEY) || '',
      loginForm: {
        username: '',
        password: ''
      },
      loginError: '',
      loggingIn: false,
      questions: [],
      currentIndex: 0,
      currentPage: 1,
      pageSize: 10,
      practiceMode: 'normal',
      randomSeed: null,
      examSession: readExamSessionState(),
      userAnswer: null,
      showResult: false,
      isCorrect: false,
      analysis: '',
      aiAnalysis: '',
      aiAnalysisMeta: {
        cached: false,
        updated_at: null
      },
      aiAnalysisLoading: false,
      loading: false,
      sidebarOpen: false,
      showWrongBook: false,
      showAnswerCard: false,
      showAiConfig: false,
      showPdfManager: false,
      wrongAnswers: [],
      jumpToPage: '',
      savedProgress: null,
      modeProgressMap: readModeProgressMap(),
      answerStatusMap: {},
      imageLoadErrors: {},
      aiConfigSaving: false,
      aiConfigTesting: false,
      pdfManagerLoading: false,
      pdfParseLoading: false,
      selectedPdfFile: null,
      selectedPdfName: '',
      pdfLibrary: {
        current_pdf: '',
        current_name: '',
        config_path: '',
        has_questions: false
      },
      autoNextOnCorrect: localStorage.getItem('autoNextOnCorrect') === '1',
      activeAiProvider: 'deepseek',
      aiForms: {
        deepseek: emptyAiForm('deepseek'),
        minimax: emptyAiForm('minimax'),
        custom: emptyAiForm('custom')
      },
      stats: {
        total_questions: 0,
        answered: 0,
        correct: 0,
        wrong_count: 0,
        total_wrong: 0,
        accuracy: 0,
        today_count: 0
      }
    }
  },
  computed: {
    isLoggedIn() {
      return !!this.authToken
    },
    modeOptions() {
      return [
        { id: 'normal', label: '顺序练习', tip: '按题号依次刷题' },
        { id: 'exam', label: '考试模式', tip: '随机抽取 100 题并计分' },
        { id: 'wrong', label: '错题练习', tip: '只刷做错的题' }
      ]
    },
    aiProviderOptions() {
      return [
        { id: 'deepseek', label: 'DeepSeek' },
        { id: 'minimax', label: 'MiniMax' },
        { id: 'custom', label: '自定义接口' }
      ]
    },
    currentQuestion() {
      return this.questions[this.currentIndex] || null
    },
    currentQuestionId() {
      return this.currentQuestion?.id || 1
    },
    currentQuestionNumber() {
      if (!this.currentQuestion) return 0
      return this.isSequenceMode ? this.currentQuestion.id : this.currentIndex + 1
    },
    currentQuestionCount() {
      if (this.isSequenceMode) {
        return this.stats.total_questions || 0
      }
      return this.questions.length
    },
    isSequenceMode() {
      return this.practiceMode === 'normal'
    },
    isFirstQuestion() {
      if (!this.currentQuestion) return true
      return this.isSequenceMode ? this.currentQuestionId <= 1 : this.currentIndex <= 0
    },
    isLastQuestion() {
      if (!this.currentQuestion) return true
      return this.isSequenceMode
        ? this.currentQuestionId >= (this.stats.total_questions || 1)
        : this.currentIndex >= this.questions.length - 1
    },
    optionEntries() {
      return Object.entries(this.currentQuestion?.options || {})
    },
    currentModeLabel() {
      const mode = this.modeOptions.find(item => item.id === this.practiceMode)
      return mode ? mode.label : '顺序练习'
    },
    activeAiProviderLabel() {
      const provider = this.aiProviderOptions.find(item => item.id === this.activeAiProvider)
      return provider ? provider.label : this.activeAiProvider
    },
    configuredAiProviders() {
      return this.aiProviderOptions.filter(provider => {
        const form = this.aiForms[provider.id]
        return !!(form && form.enabled && (form.api_key || form.masked_api_key))
      })
    },
    savedProgressText() {
      const currentModeProgress = this.modeProgressMap?.[this.practiceMode]
      if (currentModeProgress?.question_id) {
        return `当前模式做到第 ${currentModeProgress.question_id} 题`
      }
      if (!this.savedProgress?.question_id) return '暂无已保存进度'
      return `全局记录做到第 ${this.savedProgress.question_id} 题`
    },
    answerCardNumbers() {
      if (this.isSequenceMode) {
        return Array.from({ length: this.stats.total_questions || 0 }, (_, index) => index + 1)
      }
      return this.questions.map(item => item.id)
    },
    jumpInputMax() {
      return this.isSequenceMode ? (this.stats.total_questions || 1) : (this.questions.length ? Math.max(...this.questions.map(item => item.id)) : 1)
    },
    examAnsweredCount() {
      if (this.practiceMode !== 'exam') return 0
      return this.questions.filter(question => {
        const answerState = this.examSession.answers?.[String(question.id)]
        return !!answerState?.has_answered
      }).length
    },
    examScore() {
      if (this.practiceMode !== 'exam') return 0
      return this.questions.filter(question => {
        const answerState = this.examSession.answers?.[String(question.id)]
        return answerState?.is_correct === true
      }).length
    },
    isExamCompleted() {
      return this.practiceMode === 'exam' && this.questions.length > 0 && this.examAnsweredCount >= this.questions.length
    },
    examProgressText() {
      if (this.practiceMode !== 'exam' || !this.questions.length) return '0%'
      return `${Math.round((this.examAnsweredCount / this.questions.length) * 100)}%`
    },
    examWrongQuestions() {
      if (this.practiceMode !== 'exam') return []
      return this.questions
        .map((question, index) => {
          const answerState = this.examSession.answers?.[String(question.id)]
          if (!answerState?.has_answered || answerState.is_correct !== false) {
            return null
          }
          return {
            id: question.id,
            number: index + 1,
            question: question.question,
            user_answer: answerState.user_answer,
            correct_answer: answerState.correct_answer
          }
        })
        .filter(Boolean)
    }
  },
  async mounted() {
    applyAuthToken(this.authToken)
    this.authInterceptor = axios.interceptors.response.use(
      response => response,
      error => {
        if (error?.response?.status === 401 && this.authToken) {
          this.handleUnauthorized('登录已失效，请重新登录')
        }
        return Promise.reject(error)
      }
    )
    window.addEventListener('keydown', this.handleKeyPress)
    if (this.authToken) {
      await this.bootstrap()
    }
  },
  beforeUnmount() {
    window.removeEventListener('keydown', this.handleKeyPress)
    if (this.authInterceptor !== undefined) {
      axios.interceptors.response.eject(this.authInterceptor)
    }
  },
  methods: {
    persistLogin(token, username) {
      this.authToken = token
      this.loginUsername = username
      localStorage.setItem(AUTH_TOKEN_KEY, token)
      localStorage.setItem(AUTH_USER_KEY, username)
      applyAuthToken(token)
    },
    clearLoginState() {
      this.authToken = ''
      this.loginUsername = ''
      this.loginForm.password = ''
      localStorage.removeItem(AUTH_TOKEN_KEY)
      localStorage.removeItem(AUTH_USER_KEY)
      applyAuthToken('')
    },
    handleUnauthorized(message = '') {
      this.clearLoginState()
      this.questions = []
      this.wrongAnswers = []
      this.clearLocalStudyState()
      this.showWrongBook = false
      this.showAnswerCard = false
      this.showAiConfig = false
      this.showPdfManager = false
      this.sidebarOpen = false
      this.loading = false
      this.loginError = message
    },
    async login() {
      if (!this.loginForm.username || !this.loginForm.password) {
        this.loginError = '请输入账号和密码'
        return
      }
      this.loggingIn = true
      this.loginError = ''
      try {
        const response = await axios.post(`${API_BASE}/auth/login`, {
          username: this.loginForm.username,
          password: this.loginForm.password
        })
        this.persistLogin(response.data.token, response.data.username)
        this.loginForm.password = ''
        await this.bootstrap()
      } catch (error) {
        console.error('登录失败:', error)
        this.clearLoginState()
        this.loginError = error.response?.data?.detail || '登录失败，请稍后再试'
      } finally {
        this.loggingIn = false
      }
    },
    logout() {
      this.handleUnauthorized('')
    },
    async bootstrap() {
      this.loading = true
      try {
        await Promise.all([this.loadStats(), this.loadSavedProgress(), this.loadAiConfigs(), this.loadAnswerStatuses()])
        if (!this.stats.total_questions) {
          this.clearLocalStudyState()
        }
        await this.loadQuestions(1, true)
        if (this.savedProgress?.question_id) {
          await this.goToQuestionId(this.savedProgress.question_id, false)
        } else {
          this.syncQuestionState()
        }
      } finally {
        this.loading = false
      }
    },
    async loadStats() {
      const response = await axios.get(`${API_BASE}/stats`)
      this.stats = response.data
    },
    async loadAnswerStatuses() {
      try {
        const response = await axios.get(`${API_BASE}/answer-statuses`)
        this.answerStatusMap = response.data || {}
      } catch (error) {
        console.error('加载答题状态失败:', error)
      }
    },
    async loadSavedProgress() {
      try {
        const response = await axios.get(`${API_BASE}/progress`)
        this.savedProgress = response.data
        if (this.savedProgress?.practice_mode) {
          this.practiceMode = this.savedProgress.practice_mode === 'random' ? 'exam' : this.savedProgress.practice_mode
          this.randomSeed = this.savedProgress.random_seed || null
        }
      } catch (error) {
        console.error('加载进度失败:', error)
      }
    },
    persistExamSession() {
      localStorage.setItem(EXAM_SESSION_KEY, JSON.stringify(this.examSession))
    },
    startNewExam() {
      this.randomSeed = Date.now()
      this.examSession = {
        seed: this.randomSeed,
        answers: {}
      }
      this.persistExamSession()
    },
    ensureWrongSession() {
      if (this.practiceMode !== 'wrong') return
      if (!this.randomSeed) {
        this.randomSeed = Date.now()
      }
    },
    async restartExam() {
      if (this.practiceMode !== 'exam') return
      if (!confirm('确定重新开始考试吗？会清空本次考试作答并重新随机抽题。')) return
      this.startNewExam()
      this.currentIndex = 0
      this.currentPage = 1
      this.userAnswer = null
      this.showResult = false
      this.isCorrect = false
      this.analysis = ''
      this.aiAnalysis = ''
      this.aiAnalysisMeta = {
        cached: false,
        updated_at: null
      }
      await this.loadQuestions(1, true)
      if (this.questions.length) {
        this.syncQuestionState()
        await this.saveProgress(this.questions[0].id)
      }
    },
    ensureExamSession() {
      if (this.practiceMode !== 'exam') return
      if (!this.randomSeed) {
        this.startNewExam()
        return
      }
      if (this.examSession.seed !== this.randomSeed) {
        this.examSession = {
          seed: this.randomSeed,
          answers: {}
        }
        this.persistExamSession()
      }
    },
    async reshuffleWrongQuestions() {
      if (this.practiceMode !== 'wrong') return
      if (!this.questions.length) {
        alert('当前没有错题')
        return
      }
      this.randomSeed = Date.now()
      this.currentIndex = 0
      await this.loadQuestions(1, true)
      if (this.questions.length) {
        this.syncQuestionState()
        await this.saveProgress(this.questions[0].id)
      }
    },
    async saveProgress(questionId) {
      try {
        await axios.put(`${API_BASE}/progress`, {
          question_id: questionId,
          practice_mode: this.practiceMode,
          random_seed: this.randomSeed
        })
        this.savedProgress = {
          question_id: questionId,
          practice_mode: this.practiceMode,
          random_seed: this.randomSeed
        }
        this.modeProgressMap = {
          ...this.modeProgressMap,
          [this.practiceMode]: {
            question_id: questionId,
            practice_mode: this.practiceMode,
            random_seed: this.randomSeed
          }
        }
      } catch (error) {
        console.error('保存进度失败:', error)
      }
    },
    async loadQuestions(page = 1, resetList = true) {
      this.loading = true
      try {
        const params = {
          page,
          page_size: this.isSequenceMode ? this.pageSize : (this.practiceMode === 'exam' ? EXAM_QUESTION_COUNT : Math.max(this.stats.total_questions || 0, 1)),
          mode: this.practiceMode
        }
        if (this.practiceMode === 'exam') {
          this.ensureExamSession()
          params.seed = this.randomSeed
        }
        if (this.practiceMode === 'wrong') {
          this.ensureWrongSession()
        }
        const response = await axios.get(`${API_BASE}/questions`, { params })
        let questionList = response.data
        if (this.practiceMode === 'wrong' && this.randomSeed) {
          questionList = shuffleBySeed(questionList, this.randomSeed)
        }
        this.questions = resetList ? questionList : [...this.questions, ...questionList]
        this.currentPage = page
      } catch (error) {
        console.error('加载题目失败:', error)
        alert('加载题目失败，请检查后端是否正常运行。')
      } finally {
        this.loading = false
      }
    },
    async changeMode(mode) {
      const previousMode = this.practiceMode
      this.practiceMode = mode
      if (mode === 'exam') {
        const modeProgress = this.modeProgressMap?.[mode]
        if (previousMode !== 'exam' && modeProgress?.random_seed) {
          this.randomSeed = modeProgress.random_seed
        } else if (previousMode !== 'exam' && !modeProgress?.random_seed) {
          this.startNewExam()
        } else {
          this.ensureExamSession()
        }
      } else if (mode === 'wrong') {
        const modeProgress = this.modeProgressMap?.[mode]
        this.randomSeed = modeProgress?.random_seed || Date.now()
      } else {
        this.randomSeed = null
      }
      await this.loadQuestions(1, true)
      if ((mode === 'wrong' || mode === 'exam') && this.questions.length === 0) {
        this.currentIndex = 0
        this.userAnswer = null
        this.showResult = false
        this.isCorrect = false
        this.analysis = ''
        this.aiAnalysis = ''
        return
      }
      const modeProgress = this.modeProgressMap?.[mode]
      if (modeProgress?.question_id) {
        this.randomSeed = modeProgress.random_seed || this.randomSeed
        if (mode === 'exam') this.ensureExamSession()
        const restored = await this.goToQuestionId(modeProgress.question_id)
        if (!restored && this.questions.length) {
          this.currentIndex = 0
          this.syncQuestionState()
          await this.saveProgress(this.currentQuestion.id)
        }
      } else {
        this.currentIndex = 0
        this.syncQuestionState()
        await this.saveProgress(this.currentQuestionId)
      }
    },
    syncQuestionState() {
      if (!this.currentQuestion) return

      const questionId = String(this.currentQuestion.id)
      const savedStatus = this.answerStatusMap[questionId]
      const examStatus = this.examSession.answers?.[questionId]

      if (this.practiceMode === 'normal' && savedStatus?.has_answered) {
        this.userAnswer = savedStatus.user_answer || null
        this.showResult = true
        this.isCorrect = !!savedStatus.is_correct
        this.analysis = savedStatus.analysis || this.currentQuestion?.analysis || ''
        this.currentQuestion.has_answered = true
        this.currentQuestion.is_correct = savedStatus.is_correct
        this.currentQuestion.user_answer = savedStatus.user_answer
        this.currentQuestion.correct_answer = savedStatus.correct_answer || this.currentQuestion.correct_answer
      } else if (this.practiceMode === 'normal') {
        this.userAnswer = this.currentQuestion?.user_answer || null
        this.showResult = !!this.currentQuestion?.has_answered
        this.isCorrect = !!this.currentQuestion?.is_correct
        this.analysis = this.showResult ? this.currentQuestion?.analysis || '' : ''
      } else if (this.practiceMode === 'exam' && examStatus?.has_answered) {
        this.userAnswer = examStatus.user_answer || null
        this.showResult = true
        this.isCorrect = !!examStatus.is_correct
        this.analysis = examStatus.analysis || ''
        this.currentQuestion.has_answered = true
        this.currentQuestion.is_correct = examStatus.is_correct
        this.currentQuestion.user_answer = examStatus.user_answer
        this.currentQuestion.correct_answer = examStatus.correct_answer || this.currentQuestion.correct_answer
        this.currentQuestion.analysis = examStatus.analysis || this.currentQuestion.analysis
      } else {
        this.userAnswer = null
        this.showResult = false
        this.isCorrect = false
        this.analysis = ''
      }
      this.aiAnalysis = ''
      this.aiAnalysisMeta = {
        cached: false,
        updated_at: null
      }
    },
    async goToQuestionId(questionId, saveProgress = true) {
      const targetId = parseInt(questionId, 10)
      if (!targetId || targetId < 1) return false

      if (!this.isSequenceMode) {
        if (!this.questions.length) {
          await this.loadQuestions(1, true)
        }
        const index = this.questions.findIndex(item => item.id === targetId)
        if (index < 0) {
          if (!this.questions.length) return false
          this.currentIndex = 0
          this.syncQuestionState()
          if (saveProgress && this.currentQuestion?.id) {
            await this.saveProgress(this.currentQuestion.id)
          }
          return false
        }
        this.currentIndex = index
      } else {
        if (targetId > (this.stats.total_questions || 0)) return false
        const page = Math.ceil(targetId / this.pageSize)
        if (page !== this.currentPage || !this.questions.length) {
          await this.loadQuestions(page, true)
        }
        this.currentIndex = (targetId - 1) % this.pageSize
      }

      this.syncQuestionState()
      this.showAnswerCard = false
      this.showWrongBook = false
      if (saveProgress && this.currentQuestion?.id) {
        await this.saveProgress(this.currentQuestion.id)
      }
      return true
    },
    async jumpToQuestion() {
      const target = parseInt(this.jumpToPage, 10)
      this.jumpToPage = ''
      if (!target || target < 1) {
        alert('请输入有效题号')
        return
      }
      if (this.isSequenceMode && target > (this.stats.total_questions || 0)) {
        alert('请输入有效题号')
        return
      }
      if (!this.isSequenceMode && !this.questions.some(item => item.id === target)) {
        alert('请输入有效题号')
        return
      }
      await this.goToQuestionId(target)
    },
    async prevQuestion() {
      if (!this.isSequenceMode) {
        if (!this.questions.length) {
          alert(this.practiceMode === 'exam' ? '当前考试没有题目' : '当前没有错题')
          return
        }
        if (this.currentIndex <= 0) {
          alert('已经是第一题了')
          return
        }
        this.currentIndex -= 1
        this.syncQuestionState()
        if (this.currentQuestion?.id) await this.saveProgress(this.currentQuestion.id)
        return
      }
      if (this.currentQuestionId <= 1) {
        alert('已经是第一题了')
        return
      }
      await this.goToQuestionId(this.currentQuestionId - 1)
    },
    async nextQuestion() {
      if (!this.isSequenceMode) {
        if (!this.questions.length) {
          alert(this.practiceMode === 'exam' ? '当前考试没有题目' : '当前没有错题')
          return
        }
        if (this.currentIndex >= this.questions.length - 1) {
          alert(this.practiceMode === 'exam' && this.isExamCompleted ? `考试已完成，得分 ${this.examScore} 分` : '已经是最后一题了')
          return
        }
        this.currentIndex += 1
        this.syncQuestionState()
        if (this.currentQuestion?.id) await this.saveProgress(this.currentQuestion.id)
        return
      }
      if (this.currentQuestionId >= (this.stats.total_questions || 1)) {
        alert('已经是最后一题了')
        return
      }
      await this.goToQuestionId(this.currentQuestionId + 1)
    },
    selectOption(key) {
      this.userAnswer = key
    },
    optionClass(key) {
      return {
        selected: this.userAnswer === key,
        correct: this.showResult && this.currentQuestion?.correct_answer === key,
        wrong: this.showResult && this.userAnswer === key && this.userAnswer !== this.currentQuestion?.correct_answer
      }
    },
    async submitAnswer() {
      if (!this.userAnswer || !this.currentQuestion) return
      try {
        const response = await axios.post(`${API_BASE}/submit`, {
          question_id: this.currentQuestion.id,
          selected_option: this.userAnswer
        })
        this.showResult = true
        this.isCorrect = response.data.is_correct
        this.analysis = response.data.analysis || '暂无解析'

        const questionId = this.currentQuestion.id
        const userAnswer = this.userAnswer
        const isCorrect = response.data.is_correct
        const correctAnswer = response.data.correct_answer
        const analysisText = response.data.analysis || ''

        this.currentQuestion.has_answered = true
        this.currentQuestion.is_correct = isCorrect
        this.currentQuestion.correct_answer = correctAnswer
        this.currentQuestion.user_answer = userAnswer
        this.currentQuestion.analysis = analysisText

        this.answerStatusMap[String(questionId)] = {
          has_answered: true,
          user_answer: userAnswer,
          is_correct: isCorrect,
          correct_answer: correctAnswer,
          analysis: analysisText
        }

        if (this.practiceMode === 'exam') {
          this.examSession = {
            seed: this.randomSeed,
            answers: {
              ...this.examSession.answers,
              [String(questionId)]: {
                has_answered: true,
                user_answer: userAnswer,
                is_correct: isCorrect,
                correct_answer: correctAnswer,
                analysis: analysisText
              }
            }
          }
        }

        await this.loadStats()
        await this.saveProgress(questionId)
        if (isCorrect && this.autoNextOnCorrect && !this.isLastQuestion) {
          setTimeout(() => {
            this.nextQuestion()
          }, 250)
        }
        if (this.practiceMode === 'exam' && this.isExamCompleted) {
          alert(`考试完成，得分 ${this.examScore} / ${this.currentQuestionCount}`)
        }
      } catch (error) {
        console.error('提交答案失败:', error)
        alert('提交失败，请稍后再试')
      }
    },
    async loadWrongAnswers() {
      try {
        const response = await axios.get(`${API_BASE}/wrong`)
        this.wrongAnswers = response.data
      } catch (error) {
        console.error('加载错题本失败:', error)
      }
    },
    async openWrongBook() {
      await this.loadWrongAnswers()
      this.showWrongBook = true
    },
    async loadPdfLibrary() {
      this.pdfManagerLoading = true
      try {
        const response = await axios.get(`${API_BASE}/pdfs`)
        this.pdfLibrary = {
          current_pdf: response.data.current_pdf || '',
          current_name: response.data.current_name || '',
          config_path: response.data.config_path || '',
          has_questions: !!response.data.has_questions
        }
      } catch (error) {
        console.error('加载题库状态失败:', error)
        alert(error.response?.data?.detail || '加载题库状态失败')
      } finally {
        this.pdfManagerLoading = false
      }
    },
    async openPdfManager() {
      this.selectedPdfFile = null
      this.selectedPdfName = ''
      await this.loadPdfLibrary()
      this.showPdfManager = true
    },
    clearLocalStudyState() {
      this.savedProgress = null
      this.modeProgressMap = {}
      this.answerStatusMap = {}
      this.examSession = { seed: null, answers: {} }
      this.currentIndex = 0
      this.currentPage = 1
      this.userAnswer = null
      this.showResult = false
      this.isCorrect = false
      this.analysis = ''
      this.aiAnalysis = ''
      this.aiAnalysisMeta = { cached: false, updated_at: null }
      this.imageLoadErrors = {}
      localStorage.removeItem(MODE_PROGRESS_KEY)
      localStorage.removeItem(EXAM_SESSION_KEY)
    },
    resetAfterLibraryChange() {
      this.practiceMode = 'normal'
      this.randomSeed = null
      this.clearLocalStudyState()
      this.wrongAnswers = []
      this.selectedPdfFile = null
      this.selectedPdfName = ''
    },
    handlePdfFileChange(event) {
      const file = event.target?.files?.[0] || null
      this.selectedPdfFile = file
      this.selectedPdfName = file ? file.name : ''
    },
    async parseSelectedPdf() {
      if (!this.selectedPdfFile) {
        alert('请先选择 PDF 文件')
        return
      }
      if (!confirm('切换题库会重新解析 PDF，并清空当前做题记录与进度，确定继续吗？')) return

      this.pdfParseLoading = true
      try {
        const formData = new FormData()
        formData.append('file', this.selectedPdfFile)
        const response = await axios.post(`${API_BASE}/pdfs/upload`, formData, {
          headers: {
            'Content-Type': 'multipart/form-data'
          }
        })
        this.resetAfterLibraryChange()
        await Promise.all([this.loadStats(), this.loadSavedProgress(), this.loadAnswerStatuses(), this.loadPdfLibrary()])
        await this.loadQuestions(1, true)
        this.syncQuestionState()
        this.showPdfManager = false
        alert(`题库切换成功，已导入 ${response.data.imported_count} 道题目`)
      } catch (error) {
        console.error('解析 PDF 失败:', error)
        alert(error.response?.data?.detail || '解析 PDF 失败')
      } finally {
        this.pdfParseLoading = false
      }
    },
    async goToWrongQuestion(questionId) {
      this.showWrongBook = false
      if (this.practiceMode !== 'normal') {
        this.practiceMode = 'normal'
        this.randomSeed = null
        await this.loadQuestions(Math.ceil(questionId / this.pageSize), true)
      }
      await this.goToQuestionId(questionId)
    },
    async clearStudyProgress() {
      if (!confirm('确定清除上次做到的位置吗？')) return
      try {
        await axios.delete(`${API_BASE}/progress`)
        this.savedProgress = null
        this.modeProgressMap = {}
      } catch (error) {
        console.error('清除进度失败:', error)
      }
    },
    async clearAllRecords() {
      if (!confirm('确定清空做题记录、错题和学习进度吗？')) return
      try {
        await axios.delete(`${API_BASE}/reset`)
        this.savedProgress = null
        this.modeProgressMap = {}
        this.answerStatusMap = {}
        this.examSession = { seed: null, answers: {} }
        this.currentIndex = 0
        this.currentPage = 1
        this.userAnswer = null
        this.showResult = false
        this.analysis = ''
        this.aiAnalysis = ''
        this.aiAnalysisMeta = { cached: false, updated_at: null }
        await this.loadQuestions(1, true)
        await this.loadStats()
      } catch (error) {
        console.error('清空记录失败:', error)
      }
    },
    async loadAiConfigs() {
      try {
        const response = await axios.get(`${API_BASE}/ai/configs`)
        for (const provider of this.aiProviderOptions) {
          const config = response.data[provider.id]
          if (!config) continue
          const currentApiKey = this.aiForms[provider.id]?.api_key || ''
          this.aiForms[provider.id] = {
            provider: provider.id,
            api_key: currentApiKey,
            base_url: config.base_url || '',
            model_name: config.model_name || '',
            enabled: !!config.enabled,
            masked_api_key: config.masked_api_key || null
          }
        }
      } catch (error) {
        console.error('加载 AI 配置失败:', error)
      }
    },
    async saveAiConfig() {
      this.aiConfigSaving = true
      try {
        const current = this.aiForms[this.activeAiProvider]
        const response = await axios.put(`${API_BASE}/ai/configs/${this.activeAiProvider}`, current)
        this.aiForms[this.activeAiProvider] = {
          provider: this.activeAiProvider,
          api_key: current.api_key,
          base_url: response.data.base_url || '',
          model_name: response.data.model_name || '',
          enabled: !!response.data.enabled,
          masked_api_key: response.data.masked_api_key || null
        }
        alert('AI 配置已保存')
      } catch (error) {
        console.error('保存 AI 配置失败:', error)
        alert(error.response?.data?.detail || '保存 AI 配置失败')
      } finally {
        this.aiConfigSaving = false
      }
    },
    async testAiConfig() {
      this.aiConfigTesting = true
      try {
        const current = this.aiForms[this.activeAiProvider]
        const response = await axios.post(`${API_BASE}/ai/configs/${this.activeAiProvider}/test`, current)
        alert(response.data?.message || '连接成功')
      } catch (error) {
        console.error('测试 AI 配置失败:', error)
        alert(error.response?.data?.detail || '测试 AI 配置失败')
      } finally {
        this.aiConfigTesting = false
      }
    },
    switchAiProvider(providerId) {
      this.activeAiProvider = providerId
    },
    async requestAiAnalysis(forceRefresh = false) {
      if (!this.currentQuestion) return

      if (!forceRefresh && this.aiAnalysis) {
        return
      }

      this.aiAnalysisLoading = true
      try {
        const response = await axios.post(`${API_BASE}/questions/${this.currentQuestion.id}/ai-analysis`, {
          provider: this.activeAiProvider,
          force_refresh: forceRefresh
        })
        this.aiAnalysis = response.data.analysis || ''
        this.aiAnalysisMeta = {
          cached: !!response.data.cached,
          updated_at: response.data.updated_at || null
        }
      } catch (error) {
        console.error('AI 解析失败:', error)
        alert(error.response?.data?.detail || 'AI 解析失败，请检查配置')
      } finally {
        this.aiAnalysisLoading = false
      }
    },
    renderMarkdown(markdown) {
      const lines = String(markdown || '').replace(/\r/g, '').split('\n')
      const blocks = []
      let inList = false
      let inCode = false
      let codeBuffer = []

      const flushList = () => {
        if (inList) {
          blocks.push('</ul>')
          inList = false
        }
      }

      const flushCode = () => {
        if (inCode) {
          blocks.push(`<pre><code>${escapeHtml(codeBuffer.join('\n'))}</code></pre>`)
          codeBuffer = []
          inCode = false
        }
      }

      lines.forEach(line => {
        if (line.trim().startsWith('```')) {
          flushList()
          if (inCode) {
            flushCode()
          } else {
            inCode = true
          }
          return
        }

        if (inCode) {
          codeBuffer.push(line)
          return
        }

        if (!line.trim()) {
          flushList()
          return
        }

        const heading = line.match(/^(#{1,3})\s+(.*)$/)
        if (heading) {
          flushList()
          const level = heading[1].length
          blocks.push(`<h${level}>${renderInlineMarkdown(heading[2])}</h${level}>`)
          return
        }

        const listItem = line.match(/^[-*]\s+(.*)$/)
        if (listItem) {
          if (!inList) {
            blocks.push('<ul>')
            inList = true
          }
          blocks.push(`<li>${renderInlineMarkdown(listItem[1])}</li>`)
          return
        }

        flushList()
        blocks.push(`<p>${renderInlineMarkdown(line)}</p>`)
      })

      flushList()
      flushCode()
      return blocks.join('')
    },
    questionStateText(question) {
      if (this.practiceMode === 'exam') {
        const answerState = this.examSession.answers?.[String(question?.id)]
        if (!answerState?.has_answered) return '未作答'
        return answerState.is_correct ? '已答对' : '已答错'
      }
      if (!question?.has_answered) return '未作答'
      return question.is_correct ? '已答对' : '已答错'
    },
    questionStateClass(question) {
      if (this.practiceMode === 'exam') {
        const answerState = this.examSession.answers?.[String(question?.id)]
        if (!answerState?.has_answered) return ''
        return answerState.is_correct ? 'state-correct' : 'state-wrong'
      }
      if (!question?.has_answered) return ''
      return question.is_correct ? 'state-correct' : 'state-wrong'
    },
    getAnswerCardClass(number) {
      if (this.currentQuestionId === number) return 'current'
      if (this.practiceMode === 'exam') {
        const answerState = this.examSession.answers?.[String(number)]
        if (!answerState?.has_answered) return ''
        if (answerState.is_correct) return 'done-correct'
        if (answerState.is_correct === false) return 'done-wrong'
        return ''
      }
      const answerState = this.answerStatusMap[String(number)]
      if (!answerState?.has_answered) return ''
      if (answerState.is_correct) return 'done-correct'
      if (answerState.is_correct === false) return 'done-wrong'
      return ''
    },
    getImageUrl(filename) {
      const encoded = encodeURIComponent(filename)
      const token = encodeURIComponent(this.authToken || '')
      return `${API_BASE}/images/${encoded}?token=${token}`
    },
    handleImageError(filename) {
      this.imageLoadErrors = { ...this.imageLoadErrors, [filename]: true }
    },
    async resumeProgress() {
      if (!this.savedProgress?.question_id) {
        alert('暂无可恢复的进度')
        return
      }
      this.practiceMode = this.savedProgress.practice_mode === 'random' ? 'exam' : (this.savedProgress.practice_mode || 'normal')
      this.randomSeed = this.savedProgress.random_seed || null
      if (this.practiceMode === 'exam') this.ensureExamSession()
      await this.loadQuestions(1, true)
      await this.goToQuestionId(this.savedProgress.question_id, false)
    },
    async handleKeyPress(event) {
      const tag = event.target?.tagName
      if (tag === 'INPUT' || tag === 'TEXTAREA') return
      if (!this.currentQuestion) return

      switch (event.key) {
        case 'ArrowLeft':
          await this.prevQuestion()
          break
        case 'ArrowRight':
          await this.nextQuestion()
          break
        case 'Enter':
          if (this.userAnswer && !this.showResult) {
            await this.submitAnswer()
          } else if (this.showResult) {
            await this.nextQuestion()
          }
          break
        case 'Escape':
          this.showWrongBook = false
          this.showAnswerCard = false
          this.showAiConfig = false
          this.showPdfManager = false
          this.sidebarOpen = false
          break
        case 'a':
        case 'A':
          this.selectOption('A')
          break
        case 'b':
        case 'B':
          this.selectOption('B')
          break
        case 'c':
        case 'C':
          this.selectOption('C')
          break
        case 'd':
        case 'D':
          this.selectOption('D')
          break
      }
    }
  },
  watch: {
    autoNextOnCorrect(value) {
      localStorage.setItem('autoNextOnCorrect', value ? '1' : '0')
    },
    modeProgressMap: {
      deep: true,
      handler(value) {
        localStorage.setItem(MODE_PROGRESS_KEY, JSON.stringify(value))
      }
    },
    examSession: {
      deep: true,
      handler() {
        this.persistExamSession()
      }
    }
  }
}
</script>

<style>
:root {
  --bg: #09111f;
  --panel: rgba(18, 27, 45, 0.9);
  --panel-strong: rgba(14, 21, 36, 0.95);
  --line: rgba(136, 169, 255, 0.14);
  --text: #edf3ff;
  --muted: #8fa2c5;
  --accent-soft: rgba(111, 177, 255, 0.14);
  --success: #41d39a;
  --danger: #ff7a7a;
  font-family: "SimSun", "Songti SC", "STSong", serif;
  color: var(--text);
  font-size: 14px;
}

* {
  box-sizing: border-box;
}

body {
  margin: 0;
  min-width: 320px;
  min-height: 100vh;
  background:
    radial-gradient(circle at top, rgba(74, 122, 255, 0.22), transparent 28%),
    radial-gradient(circle at bottom right, rgba(42, 210, 255, 0.12), transparent 22%),
    linear-gradient(180deg, #07101d 0%, #0d1524 100%);
  color: var(--text);
}

button,
input {
  font: inherit;
}

.app-shell {
  min-height: 100vh;
  display: grid;
  grid-template-columns: 320px 1fr;
}

.login-shell {
  min-height: 100vh;
  display: grid;
  place-items: center;
  padding: 24px;
}

.login-card {
  width: min(520px, 100%);
  display: grid;
  gap: 24px;
  padding: 28px;
  border-radius: 28px;
  border: 1px solid var(--line);
  background: linear-gradient(180deg, rgba(16, 25, 43, 0.94), rgba(10, 17, 30, 0.94));
  box-shadow: 0 24px 80px rgba(0, 0, 0, 0.28);
}

.login-copy {
  display: grid;
  gap: 10px;
}

.login-form {
  display: grid;
  gap: 14px;
}

.login-form label {
  display: grid;
  gap: 8px;
}

.login-btn {
  min-height: 48px;
}

.login-error {
  margin: 0;
  color: var(--danger);
  line-height: 1.6;
}

.sidebar {
  position: sticky;
  top: 0;
  height: 100vh;
  overflow-y: auto;
  padding: 24px 18px;
  border-right: 1px solid var(--line);
  background: linear-gradient(180deg, rgba(10, 17, 30, 0.95), rgba(10, 19, 34, 0.82));
  backdrop-filter: blur(18px);
}

.sidebar-top,
.stat-row,
.question-head,
.modal-header,
.wrong-top,
.hero-card,
.hero-actions,
.ai-analysis-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
}

  .mobile-header {
    display: none;
  }

.content {
  padding: 28px;
}

.panel,
.question-card,
.hero-card {
  border: 1px solid var(--line);
  border-radius: 24px;
  background: linear-gradient(180deg, rgba(16, 25, 43, 0.92), rgba(10, 17, 30, 0.92));
  box-shadow: 0 24px 80px rgba(0, 0, 0, 0.26);
}

.panel {
  padding: 18px;
}

.panel + .panel,
.hero-card,
.question-nav,
.question-card {
  margin-bottom: 18px;
}

.hero-card {
  padding: 24px;
}

.top-rail {
  display: flex;
  align-items: center;
  gap: 12px;
  flex-wrap: wrap;
}

.bottom-nav {
  display: flex;
  gap: 10px;
  margin-top: 4px;
}

.exam-panel {
  display: grid;
  gap: 14px;
}

.exam-summary {
  display: grid;
  gap: 10px;
}

.exam-actions {
  display: flex;
  justify-content: flex-end;
}

.exam-wrong-list {
  display: grid;
  gap: 12px;
}

.exam-finished {
  padding: 14px 16px;
  border-radius: 18px;
  border: 1px solid rgba(65, 211, 154, 0.28);
  background: rgba(65, 211, 154, 0.1);
  color: var(--success);
  font-weight: 700;
}

.bottom-nav > * {
  flex: 1 1 0;
}

.compact-nav {
  position: relative;
}

.nav-btn {
  min-width: 86px;
}

.rail-btn {
  flex: 0 0 auto;
}

.rail-jump {
  flex: 1 1 220px;
}

.nav-go {
  min-width: 68px;
}

.eyebrow {
  margin: 0 0 6px;
  color: var(--muted);
  font-size: 11px;
  letter-spacing: 0.14em;
  text-transform: uppercase;
}

h1,
h2,
h3,
.panel-title {
  margin: 0;
}

.panel-title {
  margin-bottom: 12px;
}

.muted {
  margin: 0;
  color: var(--muted);
  line-height: 1.6;
  font-size: 13px;
}

.small-text {
  font-size: 12px;
}

.toggle-row {
  grid-template-columns: 18px 1fr;
  align-items: center;
  gap: 10px;
  min-height: 40px;
  padding: 6px 2px;
  color: var(--text);
}

.toggle-row input {
  width: 16px;
  height: 16px;
}

.mode-list,
.stack-actions,
.wrong-list,
.form-grid,
.options {
  display: grid;
  gap: 12px;
}

.mode-item,
.primary-btn,
.secondary-btn,
.ghost-btn,
.danger-btn,
.icon-btn,
.provider-tab,
.option-item,
.answer-cell {
  transition: 0.2s ease;
  cursor: pointer;
  border-radius: 16px;
  border: 1px solid transparent;
}

.mode-item {
  display: grid;
  gap: 4px;
  text-align: left;
  padding: 14px;
  background: rgba(255, 255, 255, 0.03);
  border-color: var(--line);
  color: var(--text);
}

.mode-item small {
  color: var(--muted);
}

.mode-item.active,
.provider-tab.active {
  border-color: rgba(111, 177, 255, 0.35);
  background: var(--accent-soft);
}

.primary-btn,
.secondary-btn,
.ghost-btn,
.danger-btn,
.icon-btn,
.provider-tab {
  padding: 10px 16px;
  color: var(--text);
}

.primary-btn {
  background: linear-gradient(135deg, #61a8ff 0%, #2d6cff 100%);
}

.secondary-btn,
.provider-tab,
.icon-btn {
  background: rgba(255, 255, 255, 0.04);
  border-color: var(--line);
}

.ghost-btn {
  background: transparent;
  border-color: var(--line);
}

.danger-btn {
  background: linear-gradient(135deg, #ff8b80 0%, #eb4e66 100%);
}

.small {
  padding: 8px 12px;
  border-radius: 12px;
}

.primary-btn:hover,
.secondary-btn:hover,
.ghost-btn:hover,
.danger-btn:hover,
.mode-item:hover,
.provider-tab:hover,
.option-item:hover,
.answer-cell:hover,
.icon-btn:hover {
  transform: translateY(-1px);
  box-shadow: 0 10px 20px rgba(0, 0, 0, 0.18);
}

.question-nav,
.jump-box,
.actions,
.hero-actions,
.provider-tabs {
  display: flex;
  align-items: center;
  gap: 10px;
  flex-wrap: wrap;
}

.jump-box input,
.form-grid input,
.login-form input {
  width: 100%;
  border-radius: 14px;
  border: 1px solid var(--line);
  background: rgba(255, 255, 255, 0.04);
  padding: 11px 14px;
  color: var(--text);
}

.question-card {
  padding: 24px;
  display: grid;
  gap: 18px;
}

.question-state,
.provider-tag {
  display: inline-flex;
  align-items: center;
  padding: 8px 12px;
  border-radius: 999px;
  background: rgba(255, 255, 255, 0.06);
  color: var(--muted);
  font-size: 12px;
}

.state-correct {
  background: rgba(65, 211, 154, 0.14);
  color: var(--success);
}

.state-wrong {
  background: rgba(255, 122, 122, 0.14);
  color: var(--danger);
}

.question-text {
  font-size: 18px;
  line-height: 1.7;
  font-weight: 600;
}

.question-images {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(220px, 1fr));
  gap: 14px;
}

.image-card {
  border-radius: 18px;
  border: 1px solid var(--line);
  background: rgba(255, 255, 255, 0.03);
  padding: 10px;
}

.question-image {
  display: block;
  width: 100%;
  max-height: 300px;
  object-fit: contain;
  border-radius: 12px;
  background: #0b1220;
}

.image-fallback {
  min-height: 140px;
  display: grid;
  place-items: center;
  text-align: center;
  color: var(--muted);
}

.warn-box,
.result-box,
.ai-analysis-box {
  border-radius: 20px;
  padding: 18px;
}

.warn-box {
  border: 1px solid rgba(255, 184, 92, 0.26);
  background: rgba(255, 184, 92, 0.08);
  color: #ffd392;
}

.option-item {
  display: grid;
  grid-template-columns: 42px 1fr;
  gap: 14px;
  padding: 14px;
  text-align: left;
  background: rgba(255, 255, 255, 0.03);
  border-color: var(--line);
  color: var(--text);
}

.option-key {
  width: 42px;
  height: 42px;
  display: grid;
  place-items: center;
  border-radius: 12px;
  background: rgba(255, 255, 255, 0.04);
  border: 1px solid var(--line);
  color: var(--muted);
  font-weight: 700;
}

.option-item.selected {
  border-color: rgba(111, 177, 255, 0.4);
  background: rgba(111, 177, 255, 0.12);
  box-shadow: inset 0 0 0 1px rgba(111, 177, 255, 0.12);
}

.option-item.selected .option-key {
  background: linear-gradient(135deg, #4d79ff 0%, #2ed3ff 100%);
  border-color: transparent;
  color: #fff;
}

.option-item.correct {
  border-color: rgba(65, 211, 154, 0.35);
  background: rgba(65, 211, 154, 0.1);
}

.option-item.correct .option-key {
  background: rgba(65, 211, 154, 0.16);
  border-color: rgba(65, 211, 154, 0.3);
  color: var(--success);
}

.option-item.wrong {
  border-color: rgba(255, 122, 122, 0.35);
  background: rgba(255, 122, 122, 0.08);
}

.option-item.wrong .option-key {
  background: rgba(255, 122, 122, 0.14);
  border-color: rgba(255, 122, 122, 0.3);
  color: var(--danger);
}

.result-box.result-correct {
  border: 1px solid rgba(65, 211, 154, 0.24);
  background: rgba(65, 211, 154, 0.08);
}

.result-box.result-wrong {
  border: 1px solid rgba(255, 122, 122, 0.24);
  background: rgba(255, 122, 122, 0.08);
}

.result-title {
  margin: 0 0 10px;
  font-size: 16px;
  font-weight: 700;
}

.analysis-box {
  margin-top: 12px;
  padding-top: 12px;
  border-top: 1px dashed var(--line);
}

.ai-switch-bar {
  display: grid;
  gap: 8px;
}

.quick-ai-list {
  display: flex;
  gap: 8px;
  flex-wrap: wrap;
}

.quick-ai-btn {
  padding: 6px 10px;
  border-radius: 999px;
  border: 1px solid var(--line);
  background: rgba(255, 255, 255, 0.04);
  color: var(--text);
  cursor: pointer;
}

.quick-ai-btn.active {
  background: var(--accent-soft);
  border-color: rgba(111, 177, 255, 0.35);
}

.ai-analysis-box {
  border: 1px solid var(--line);
  background: linear-gradient(180deg, rgba(8, 14, 26, 0.95), rgba(11, 19, 34, 0.9));
}

.markdown-body {
  line-height: 1.8;
  color: var(--text);
}

.markdown-body h1,
.markdown-body h2,
.markdown-body h3 {
  margin: 18px 0 8px;
}

.markdown-body p,
.markdown-body ul,
.markdown-body pre {
  margin: 10px 0;
}

.markdown-body ul {
  padding-left: 20px;
}

.markdown-body code {
  padding: 2px 6px;
  border-radius: 6px;
  background: rgba(255, 255, 255, 0.08);
  color: #a8d6ff;
}

.markdown-body pre {
  padding: 14px;
  overflow: auto;
  border-radius: 14px;
  background: rgba(255, 255, 255, 0.05);
  border: 1px solid var(--line);
}

.markdown-body pre code {
  padding: 0;
  background: transparent;
}

.success {
  color: var(--success);
}

.danger {
  color: var(--danger);
}

.empty-state {
  min-height: 240px;
  display: grid;
  place-items: center;
  text-align: center;
  padding: 36px;
  border-radius: 24px;
  border: 1px dashed var(--line);
  background: rgba(255, 255, 255, 0.03);
}

.small-state {
  min-height: auto;
  padding: 20px;
}

.modal-overlay {
  position: fixed;
  inset: 0;
  z-index: 40;
  display: grid;
  place-items: center;
  padding: 20px;
  background: rgba(4, 8, 16, 0.68);
  backdrop-filter: blur(8px);
}

.modal {
  width: min(760px, 100%);
  max-height: 90vh;
  overflow: hidden;
  border-radius: 24px;
  border: 1px solid var(--line);
  background: var(--panel-strong);
  box-shadow: 0 26px 90px rgba(0, 0, 0, 0.3);
}

.modal.large {
  width: min(920px, 100%);
}

.modal-header,
.modal-body {
  padding: 18px 20px;
}

.modal-header {
  border-bottom: 1px solid var(--line);
}

.modal-body {
  max-height: calc(90vh - 78px);
  overflow: auto;
  display: grid;
  gap: 16px;
}

.wrong-item,
.ai-config-card {
  border-radius: 18px;
  border: 1px solid var(--line);
  background: rgba(255, 255, 255, 0.03);
  padding: 16px;
}

.pdf-manager-card {
  display: grid;
  gap: 14px;
}

.answer-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(54px, 1fr));
  gap: 10px;
}

.answer-cell {
  padding: 12px 0;
  background: rgba(255, 255, 255, 0.04);
  border-color: var(--line);
  color: var(--text);
}

.answer-cell.current {
  background: linear-gradient(135deg, #68b0ff 0%, #2d6cff 100%);
}

.answer-cell.done-correct {
  background: rgba(65, 211, 154, 0.14);
  border-color: rgba(65, 211, 154, 0.32);
  color: var(--success);
}

.answer-cell.done-wrong {
  background: rgba(255, 122, 122, 0.14);
  border-color: rgba(255, 122, 122, 0.32);
  color: var(--danger);
}

.overlay {
  display: none;
}

.mobile-only {
  display: none;
}

@media (max-width: 980px) {
  .app-shell {
    grid-template-columns: 1fr;
  }

  .sidebar {
    position: fixed;
    left: 0;
    top: 0;
    bottom: 0;
    z-index: 50;
    width: min(320px, 90vw);
    transform: translateX(-100%);
    transition: transform 0.24s ease;
    padding: 18px 14px 24px;
    border-right: none;
    box-shadow: 24px 0 60px rgba(0, 0, 0, 0.32);
  }

  .sidebar .panel {
    padding: 12px;
    border-radius: 16px;
    margin-bottom: 10px;
  }

  .sidebar .panel-title {
    margin-bottom: 8px;
    font-size: 13px;
  }

  .sidebar .eyebrow {
    font-size: 10px;
    margin-bottom: 2px;
  }

  .sidebar .stat-row {
    font-size: 12px;
    gap: 8px;
  }

  .sidebar .muted {
    font-size: 12px;
    line-height: 1.45;
  }

  .sidebar .mode-list,
  .sidebar .stack-actions {
    gap: 8px;
  }

  .sidebar .mode-item {
    padding: 10px 12px;
    border-radius: 12px;
  }

  .sidebar .mode-item small {
    font-size: 11px;
    line-height: 1.35;
  }

  .sidebar .secondary-btn,
  .sidebar .ghost-btn,
  .sidebar .danger-btn {
    min-height: 36px;
    padding: 6px 10px;
    border-radius: 12px;
    font-size: 12px;
  }

  .sidebar .toggle-row {
    min-height: 34px;
    padding: 2px 0;
    gap: 8px;
    font-size: 12px;
  }

  .sidebar .toggle-row input {
    width: 14px;
    height: 14px;
  }

  .sidebar.open {
    transform: translateX(0);
  }

  .mobile-header {
    position: sticky;
    top: 0;
    z-index: 30;
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 10px;
    padding: 8px 10px;
    border-bottom: 1px solid var(--line);
    background: rgba(7, 14, 26, 0.92);
    backdrop-filter: blur(20px);
  }

.mobile-header h2 {
  font-size: 14px;
  line-height: 1.1;
}

  .mobile-header .eyebrow {
    margin-bottom: 0;
    font-size: 9px;
  }

  .content {
    padding: 14px;
  }

  .panel,
  .hero-card,
  .question-card {
    border-radius: 20px;
  }

  .compact-nav {
    position: static;
    margin-bottom: 12px;
    background: rgba(10, 18, 32, 0.84);
  }

  .panel {
    padding: 14px;
  }

  .hero-card {
    display: none;
  }

  .top-rail {
    display: grid;
    grid-template-columns: minmax(0, 1fr) 56px;
    gap: 5px;
    align-items: center;
  }

  .question-card {
    padding: 18px 16px 20px;
    gap: 16px;
  }

  .question-text {
    font-size: 16px;
    line-height: 1.65;
  }

  .question-state,
  .provider-tag {
    align-self: flex-start;
  }

  .question-head .eyebrow {
    margin-bottom: 0;
    font-size: 10px;
  }

  .question-images {
    grid-template-columns: 1fr;
  }

  .question-image {
    max-height: 220px;
  }

  .hero-card,
  .question-nav,
  .question-head,
  .hero-actions {
    flex-direction: column;
    align-items: stretch;
  }

  .question-nav {
    padding: 6px 7px;
    gap: 5px;
  }

  .nav-btn,
  .nav-go,
  .rail-btn {
    min-height: 30px;
    padding: 4px 7px;
    font-size: 11px;
    border-radius: 12px;
  }

  .jump-box {
    display: contents;
  }

  .rail-jump {
    min-width: 0;
  }

  .bottom-nav {
    position: static;
    padding: 0;
    border-radius: 0;
    background: transparent;
    backdrop-filter: none;
    gap: 8px;
  }

  .jump-box input {
    flex: 1;
    min-height: 30px;
    padding: 4px 8px;
    font-size: 11px;
    border-radius: 12px;
  }

  .nav-go {
    min-height: 30px;
    padding: 4px 6px;
    border-radius: 12px;
  }

  .hero-actions,
  .actions,
  .provider-tabs {
    display: grid;
    grid-template-columns: 1fr 1fr;
    gap: 8px;
  }

  .hero-actions > *,
  .actions > *,
  .provider-tabs > * {
    width: 100%;
  }

  .actions {
    grid-template-columns: repeat(3, minmax(0, 1fr));
  }

  .actions .primary-btn {
    grid-column: 1 / -1;
  }

  .actions .primary-btn,
  .actions .secondary-btn,
  .actions .ghost-btn {
    min-height: 32px;
    padding: 4px 6px;
    font-size: 11px;
    border-radius: 11px;
  }

  .mode-item,
  .primary-btn,
  .secondary-btn,
  .ghost-btn,
  .danger-btn,
  .provider-tab {
    min-height: 44px;
  }

  .hero-card .muted {
    font-size: 13px;
    line-height: 1.55;
  }

  .rail-btn {
    padding-inline: 7px;
  }

  .option-item {
    grid-template-columns: 38px 1fr;
    gap: 12px;
    padding: 10px;
    border-radius: 14px;
  }

  .option-key {
    width: 34px;
    height: 34px;
    border-radius: 9px;
    font-size: 12px;
  }

  .result-box,
  .ai-analysis-box,
  .warn-box {
    padding: 14px;
    border-radius: 16px;
  }

  .ai-switch-bar {
    gap: 6px;
  }

  .quick-ai-list {
    gap: 6px;
  }

  .quick-ai-btn {
    padding: 4px 8px;
    font-size: 11px;
  }

  .markdown-body h1,
  .markdown-body h2,
  .markdown-body h3 {
    margin-top: 14px;
  }

  .modal-overlay {
    padding: 10px;
    align-items: end;
  }

  .modal,
  .modal.large {
    width: 100%;
    max-height: 88vh;
    border-radius: 22px 22px 0 0;
  }

  .modal-header,
  .modal-body {
    padding: 16px 14px;
  }

  .wrong-item,
  .ai-config-card {
    padding: 14px;
    border-radius: 16px;
  }

  .answer-grid {
    grid-template-columns: repeat(auto-fill, minmax(44px, 1fr));
    gap: 8px;
  }

  .answer-cell {
    padding: 10px 0;
    border-radius: 12px;
  }

  .overlay.active {
    display: block;
    position: fixed;
    inset: 0;
    z-index: 45;
    background: rgba(4, 8, 16, 0.48);
  }

  .mobile-only {
    display: inline-flex;
  }
}

@media (max-width: 640px) {
  .hero-actions,
  .provider-tabs {
    grid-template-columns: 1fr;
  }

  .actions {
    grid-template-columns: repeat(3, minmax(0, 1fr));
    gap: 6px;
  }

  .sidebar {
    width: min(340px, 92vw);
  }

  .question-head {
    gap: 8px;
  }

  .question-text {
    font-size: 15px;
  }

  .compact-nav {
    padding: 5px;
  }

  .top-rail {
    grid-template-columns: minmax(0, 1fr) 52px;
  }

  .bottom-nav {
    gap: 6px;
  }

  .question-nav {
    gap: 8px;
  }

  .nav-btn,
  .nav-go,
  .rail-btn {
    min-width: 0;
    font-size: 10px;
  }

  .actions .primary-btn,
  .actions .secondary-btn,
  .actions .ghost-btn {
    min-height: 30px;
    padding: 3px 5px;
    font-size: 10px;
  }

  .actions .primary-btn {
    grid-column: 1 / -1;
    min-height: 40px;
    padding: 8px 10px;
    font-size: 12px;
    border-radius: 12px;
  }

  .mobile-header .icon-btn {
    min-height: 30px;
    padding: 4px 8px;
    border-radius: 10px;
  }

  .wrong-top,
  .stat-row {
    gap: 8px;
    font-size: 14px;
  }
}
</style>
