        // 全局变量
        let currentUser = null;
        let accounts = [];
        let tasks = [];
        let logs = [];
        let stats = {};

        // 初始化
        document.addEventListener('DOMContentLoaded', function() {
            checkLoginStatus();
            initEventListeners();
        });

        // 检查登录状态
        function checkLoginStatus() {
            const savedUser = localStorage.getItem('mimotion_user');
            if (savedUser) {
                currentUser = JSON.parse(savedUser);
                showMainPage();
                loadUserData();
            } else {
                showLoginPage();
            }
        }

        // 初始化事件监听器
        function initEventListeners() {
            document.getElementById('loginForm').addEventListener('submit', handleLogin);
            document.getElementById('registerForm').addEventListener('submit', handleRegister);
            document.getElementById('addAccountForm').addEventListener('submit', handleAddAccount);
            document.getElementById('editAccountForm').addEventListener('submit', handleEditAccount);
            document.getElementById('addTaskForm').addEventListener('submit', handleAddTask);
            document.getElementById('editTaskForm').addEventListener('submit', handleEditTask);
        }

        // 修改任务
        function editTask(taskId) {
            const task = tasks.find(t => t.id === taskId);
            if (!task) {
                showAlert('任务不存在', 'error');
                return;
            }

            // 填充表单
            document.getElementById('editTaskId').value = task.id;
            document.getElementById('editTaskName').value = task.name;
            document.getElementById('editTaskDescription').value = task.description || '';

            // 检查是否是自定义cron表达式
            const cronSelect = document.getElementById('editTaskCron');
            const presetOptions = Array.from(cronSelect.options).map(opt => opt.value);
            const isCustomCron = !presetOptions.includes(task.cron_expression) && task.cron_expression !== '';

            if (isCustomCron) {
                // 自定义表达式
                cronSelect.value = 'custom';
                handleEditCronChange();  // 显示自定义输入框
                document.getElementById('editCustomCron').value = task.cron_expression;
            } else {
                // 预设表达式
                cronSelect.value = task.cron_expression || '';
                handleEditCronChange();  // 更新显示状态
            }

            document.getElementById('editTaskIncrementType').value = task.increment_type || 'fixed';
            document.getElementById('editTaskIsActive').value = task.is_active ? 'true' : 'false';

            // 根据步数类型显示不同字段
            toggleEditIncrementFields();

            if (task.increment_type === 'random') {
                document.getElementById('editTaskBaseSteps').value = task.steps;
                document.getElementById('editTaskMinIncrement').value = task.min_increment || 500;
                document.getElementById('editTaskMaxIncrement').value = task.max_increment || 1000;
            } else {
                document.getElementById('editTaskSteps').value = task.steps;
            }

            // 加载账号列表
            loadEditTaskAccounts(task.account_ids || []);

            // 显示模态框
            document.getElementById('editTaskModal').style.display = 'block';
        }

        // 加载修改任务的账号列表
        function loadEditTaskAccounts(selectedAccountIds = []) {
            const accountsList = document.getElementById('editTaskAccountsList');

            if (accounts.length === 0) {
                accountsList.innerHTML = '<div class="text-muted">请先添加小米运动账号</div>';
                return;
            }

            accountsList.innerHTML = `
                <label class="checkbox-row mb-8">
                    <input type="checkbox" id="selectAllEditTaskAccounts" onclick="toggleSelectAllEditTaskAccounts()" class="checkbox-large">
                    <span class="font-semibold">全选/取消全选</span>
                </label>
                ${accounts.map(account => {
                    const nickname = account.nickname || account.username;
                    const maskedUsername = maskUsername(account.username);
                    const checked = selectedAccountIds.includes(account.id) ? 'checked' : '';
                    return `
                        <label class="checkbox-row checkbox-tight">
                            <input type="checkbox" class="edit-task-account-checkbox checkbox-large" value="${account.id}" ${checked}>
                            <span class="text-sm">${nickname} (${maskedUsername})</span>
                        </label>
                    `;
                }).join('')}
            `;

            // 添加全选复选框事件监听
            const selectAllCheckbox = document.getElementById('selectAllEditTaskAccounts');
            if (selectAllCheckbox) {
                selectAllCheckbox.addEventListener('change', function() {
                    const checkboxes = document.querySelectorAll('.edit-task-account-checkbox');
                    checkboxes.forEach(cb => cb.checked = selectAllCheckbox.checked);
                });
            }

            // 添加账号复选框事件监听
            const accountCheckboxes = document.querySelectorAll('.edit-task-account-checkbox');
            accountCheckboxes.forEach(cb => {
                cb.addEventListener('change', updateEditTaskSelectAllState);
            });
        }

        // 全选/取消全选修改任务账号
        function toggleSelectAllEditTaskAccounts() {
            const selectAll = document.getElementById('selectAllEditTaskAccounts');
            const checkboxes = document.querySelectorAll('.edit-task-account-checkbox');
            checkboxes.forEach(cb => {
                cb.checked = selectAll.checked;
            });
        }

        // 更新修改任务账号全选状态
        function updateEditTaskSelectAllState() {
            const selectAll = document.getElementById('selectAllEditTaskAccounts');
            if (!selectAll) return;

            const checkboxes = document.querySelectorAll('.edit-task-account-checkbox');
            if (checkboxes.length === 0) {
                selectAll.checked = false;
                return;
            }

            const allChecked = Array.from(checkboxes).every(cb => cb.checked);
            selectAll.checked = allChecked;
        }

        // 处理修改任务表单
        async function handleEditTask(e) {
            e.preventDefault();

            const taskId = document.getElementById('editTaskId').value;
            const name = document.getElementById('editTaskName').value.trim();
            const description = document.getElementById('editTaskDescription').value.trim();
            const cronSelect = document.getElementById('editTaskCron').value;
            const incrementType = document.getElementById('editTaskIncrementType').value;

            // 获取cron表达式
            let cronExpression;
            if (cronSelect === 'custom') {
                cronExpression = document.getElementById('editCustomCron').value.trim();
                if (!cronExpression) {
                    showAlert('请输入自定义Cron表达式', 'error');
                    return;
                }
            } else {
                cronExpression = cronSelect;
            }

            // 获取选中的账号ID列表
            const selectedAccountCheckboxes = document.querySelectorAll('.edit-task-account-checkbox:checked');
            const selectedAccountIds = Array.from(selectedAccountCheckboxes).map(cb => parseInt(cb.value));

            let steps, minIncrement, maxIncrement;

            if (incrementType === 'random') {
                steps = parseInt(document.getElementById('editTaskBaseSteps').value);
                minIncrement = parseInt(document.getElementById('editTaskMinIncrement').value);
                maxIncrement = parseInt(document.getElementById('editTaskMaxIncrement').value);

                if (minIncrement >= maxIncrement) {
                    showAlert('最大增长步数必须大于最小增长步数', 'error');
                    return;
                }
            } else {
                steps = parseInt(document.getElementById('editTaskSteps').value);
                minIncrement = 500;
                maxIncrement = 1000;
            }

            const isActive = document.getElementById('editTaskIsActive').value === 'true';

            if (!name || !cronExpression) {
                showAlert('请输入任务名称和执行时间', 'error');
                return;
            }

            try {
                const response = await fetch(`/api/tasks/${taskId}`, {
                    method: 'PUT',
                    headers: {
                        'Content-Type': 'application/json',
                        'X-User-ID': currentUser.id
                    },
                    body: JSON.stringify({
                        name,
                        description,
                        cron_expression: cronExpression,
                        steps,
                        increment_type: incrementType,
                        min_increment: minIncrement,
                        max_increment: maxIncrement,
                        account_ids: selectedAccountIds,
                        is_active: isActive
                    })
                });

                const data = await response.json();

                if (data.success) {
                    showAlert('任务修改成功', 'success');
                    closeModal('editTaskModal');
                    loadTasks();
                    loadStats();
                } else {
                    showAlert(data.message, 'error');
                }
            } catch (error) {
                showAlert('修改任务异常: ' + error.message, 'error');
            }
        }

        // 切换标签页
        function switchTab(tab) {
            document.querySelectorAll('.tab').forEach(t => t.classList.remove('active'));
            document.querySelectorAll('.tab-content').forEach(c => c.classList.remove('active'));
            
            event.target.classList.add('active');
            document.getElementById(tab + 'Tab').classList.add('active');
        }

        // 显示登录页面
        function showLoginPage() {
            document.getElementById('loginPage').classList.remove('hidden');
            document.getElementById('mainPage').classList.add('hidden');
        }

        // 显示主页面
        function showMainPage() {
            document.getElementById('loginPage').classList.add('hidden');
            document.getElementById('mainPage').classList.remove('hidden');
        }

        // 处理登录
        async function handleLogin(e) {
            e.preventDefault();
            
            const username = document.getElementById('loginUsername').value.trim();
            const password = document.getElementById('loginPassword').value.trim();
            
            if (!username || !password) {
                showAlert('请输入用户名和密码', 'error');
                return;
            }

            try {
                const response = await fetch('/api/auth/login', {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({ username, password })
                });

                const data = await response.json();

                if (data.success) {
                    currentUser = data.user;
                    localStorage.setItem('mimotion_user', JSON.stringify(currentUser));
                    showMainPage();
                    loadUserData();
                    showAlert('登录成功', 'success');
                } else {
                    showAlert(data.message, 'error');
                }
            } catch (error) {
                showAlert('登录异常: ' + error.message, 'error');
            }
        }

        // 处理注册
        async function handleRegister(e) {
            e.preventDefault();
            
            const username = document.getElementById('registerUsername').value.trim();
            const email = document.getElementById('registerEmail').value.trim();
            const password = document.getElementById('registerPassword').value.trim();
            
            if (!username || !password) {
                showAlert('请输入用户名和密码', 'error');
                return;
            }

            try {
                const response = await fetch('/api/auth/register', {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({ username, email, password })
                });

                const data = await response.json();

                if (data.success) {
                    showAlert('注册成功，请登录', 'success');
                    switchTab('login');
                } else {
                    showAlert(data.message, 'error');
                }
            } catch (error) {
                showAlert('注册异常: ' + error.message, 'error');
            }
        }

        // 加载用户数据
        async function loadUserData(options = {}) {
            if (!currentUser) return;

            const { preserveAccountSelection = false } = options;

            // 更新用户信息显示
            document.getElementById('userName').textContent = currentUser.username;
            document.getElementById('userEmail').textContent = currentUser.email || '未设置邮箱';
            document.getElementById('userAvatar').textContent = currentUser.username.charAt(0).toUpperCase();

            // 加载各种数据
            await Promise.all([
                loadStats(),
                loadAccounts(preserveAccountSelection),
                loadTasks(),
                loadLogs()
            ]);
        }

        // 加载统计信息
        async function loadStats() {
            try {
                const response = await fetch('/api/stats', {
                    headers: { 'X-User-ID': currentUser.id }
                });
                const data = await response.json();

                if (data.success) {
                    stats = data.stats;
                    renderStats();
                }
            } catch (error) {
                console.error('加载统计信息失败:', error);
            }
        }

        // 渲染统计信息
        function renderStats() {
            const statsGrid = document.getElementById('statsGrid');
            statsGrid.innerHTML = `
                <div class="stat-card">
                    <div class="stat-value">${stats.total_accounts || 0}</div>
                    <div class="stat-label">总账号数</div>
                </div>
                <div class="stat-card">
                    <div class="stat-value">${stats.active_accounts || 0}</div>
                    <div class="stat-label">活跃账号</div>
                </div>
                <div class="stat-card">
                    <div class="stat-value">${stats.total_tasks || 0}</div>
                    <div class="stat-label">定时任务</div>
                </div>
                <div class="stat-card">
                    <div class="stat-value">${stats.success_logs || 0}</div>
                    <div class="stat-label">成功执行</div>
                </div>
            `;
        }

        // 加载账号列表
        async function loadAccounts(preserveSelection = false) {
            const selectedAccountIds = preserveSelection
                ? Array.from(document.querySelectorAll('.account-checkbox:checked')).map(cb => cb.value)
                : [];

            try {
                const response = await fetch('/api/accounts', {
                    headers: { 'X-User-ID': currentUser.id }
                });
                const data = await response.json();

                if (data.success) {
                    accounts = data.accounts;
                    renderAccounts(selectedAccountIds, preserveSelection);
                }
            } catch (error) {
                console.error('加载账号列表失败:', error);
            }
        }

        // 渲染账号列表
        function renderAccounts(selectedAccountIds = [], preserveSelection = false) {
            const accountsList = document.getElementById('accountsList');
            const getIsChecked = account => preserveSelection
                ? selectedAccountIds.includes(String(account.id))
                : !!account.is_active;
            
            if (accounts.length === 0) {
                accountsList.innerHTML = '<div class="empty-state">暂无账号，请添加小米运动账号</div>';
                return;
            }

            accountsList.innerHTML = `
                <div class="mb-16">
                    <label class="checkbox-row mb-8">
                        <input type="checkbox" id="selectAllAccounts" onclick="toggleSelectAll()" class="checkbox-large">
                        <span class="font-semibold">全选/取消全选</span>
                    </label>
                </div>
                <table class="table">
                    <thead>
                        <tr>
                            <th class="table-col-40">选择</th>
                            <th>昵称</th>
                            <th>账号</th>
                            <th>状态</th>
                            <th>最后同步</th>
                            <th>操作</th>
                        </tr>
                    </thead>
                    <tbody>
                        ${accounts.map(account => {
                            const isChecked = getIsChecked(account);
                            return `
                            <tr>
                                <td>
                                    <input type="checkbox" class="account-checkbox checkbox-large" value="${account.id}" ${isChecked ? 'checked' : ''}>
                                </td>
                                <td>${account.nickname || account.username}</td>
                                <td>${maskUsername(account.username)}</td>
                                <td>
                                    <span class="status-badge ${account.is_active ? 'status-success' : 'status-failed'}">
                                        ${account.is_active ? '活跃' : '禁用'}
                                    </span>
                                </td>
                                <td>${account.last_sync ? formatDateTime(account.last_sync) : '从未同步'}</td>
                                <td>
                                    <button class="btn btn-primary btn-gap" onclick="editAccount(${account.id})">修改</button>
                                    <button class="btn btn-danger" onclick="deleteAccount(${account.id})">删除</button>
                                </td>
                            </tr>
                        `;
                        }).join('')}
                    </tbody>
                </table>
            `;
            const selectAllCheckbox = document.getElementById('selectAllAccounts');
            if (selectAllCheckbox) {
                const totalAccounts = accounts.length;
                const selectedCount = accounts.filter(getIsChecked).length;
                selectAllCheckbox.checked = totalAccounts > 0 && selectedCount === totalAccounts;
            }

            accountsList.querySelectorAll('.account-checkbox').forEach(cb => {
                cb.addEventListener('change', updateSelectAllState);
            });
        }

        // 全选/取消全选
        function toggleSelectAll() {
            const selectAll = document.getElementById('selectAllAccounts');
            const checkboxes = document.querySelectorAll('.account-checkbox');
            checkboxes.forEach(cb => {
                cb.checked = selectAll.checked;
            });
            updateSelectAllState();
        }

        function updateSelectAllState() {
            const selectAll = document.getElementById('selectAllAccounts');
            if (!selectAll) return;

            const checkboxes = document.querySelectorAll('.account-checkbox');
            if (checkboxes.length === 0) {
                selectAll.checked = false;
                return;
            }

            const allChecked = Array.from(checkboxes).every(cb => cb.checked);
            selectAll.checked = allChecked;
        }

        // 加载任务列表
        async function loadTasks() {
            try {
                const response = await fetch('/api/tasks', {
                    headers: { 'X-User-ID': currentUser.id }
                });
                const data = await response.json();

                if (data.success) {
                    tasks = data.tasks;
                    renderTasks();
                }
            } catch (error) {
                console.error('加载任务列表失败:', error);
            }
        }

        // 渲染任务列表
        function renderTasks() {
            const tasksList = document.getElementById('tasksList');
            
            if (tasks.length === 0) {
                tasksList.innerHTML = '<div class="empty-state">暂无定时任务，请添加定时任务</div>';
                return;
            }

            tasksList.innerHTML = `
                <table class="table">
                    <thead>
                        <tr>
                            <th>任务名称</th>
                            <th>执行时间</th>
                            <th>步数</th>
                            <th>状态</th>
                            <th>操作</th>
                        </tr>
                    </thead>
                    <tbody>
                        ${tasks.map(task => `
                            <tr>
                                <td>${task.name}</td>
                                <td>${formatCronExpression(task.cron_expression)}</td>
                                <td>${task.steps}</td>
                                <td>
                                    <span class="status-badge ${task.is_active ? 'status-success' : 'status-failed'}">
                                        ${task.is_active ? '启用' : '禁用'}
                                    </span>
                                </td>
                                <td>
                                    <button class="btn btn-primary btn-gap" onclick="editTask(${task.id})">修改</button>
                                    <button class="btn btn-danger" onclick="deleteTask(${task.id})">删除</button>
                                </td>
                            </tr>
                        `).join('')}
                    </tbody>
                </table>
            `;
        }

        // 加载日志列表
        async function loadLogs() {
            try {
                const response = await fetch('/api/logs?per_page=10', {
                    headers: { 'X-User-ID': currentUser.id }
                });
                const data = await response.json();

                if (data.success) {
                    logs = data.logs;
                    renderLogs();
                }
            } catch (error) {
                console.error('加载日志列表失败:', error);
            }
        }

        // 渲染日志列表
        function renderLogs() {
            const logsList = document.getElementById('logsList');
            
            if (logs.length === 0) {
                logsList.innerHTML = '<div class="empty-state">暂无执行日志</div>';
                return;
            }

            logsList.innerHTML = `
                <table class="table">
                    <thead>
                        <tr>
                            <th class="table-col-150">时间</th>
                            <th class="table-col-140">账号</th>
                            <th class="table-col-120">任务</th>
                            <th class="table-col-80">类型</th>
                            <th class="table-col-80">步数</th>
                            <th class="table-col-80">状态</th>
                            <th class="table-col-min-200">消息</th>
                        </tr>
                    </thead>
                    <tbody>
                        ${logs.map(log => `
                            <tr>
                                <td class="table-col-150 nowrap">${formatDateTime(log.created_at)}</td>
                                <td class="table-col-140">${renderLogAccount(log)}</td>
                                <td class="table-col-120 max-w-120 ellipsis" title="${log.task ? log.task.name : '-'}">${log.task ? log.task.name : '-'}</td>
                                <td class="table-col-80 text-center">${log.execution_type === 'manual' ? '手动' : '定时'}</td>
                                <td class="table-col-80 text-center">${log.steps || '-'}</td>
                                <td class="table-col-80">
                                    <span class="status-badge status-${log.status}">
                                        ${log.status === 'success' ? '成功' : log.status === 'failed' ? '失败' : '运行中'}
                                    </span>
                                </td>
                                <td class="table-col-min-200 word-break">${log.message}</td>
                            </tr>
                        `).join('')}
                    </tbody>
                </table>
            `;
        }

        function renderLogAccount(log) {
            if (!log.account) {
                return '-';
            }
            const name = log.account.nickname || log.account.username || '-';
            const masked = log.account.username ? maskUsername(log.account.username) : '';
            const maskedLine = masked ? `<div class="log-account-sub">${masked}</div>` : '';
            return `<div class="log-account-name">${name}</div>${maskedLine}`;
        }

        // 更新步数显示
        function updateStepValue(value) {
            document.getElementById('stepValue').textContent = parseInt(value).toLocaleString();
        }

        // 执行刷步数
        async function executeSteps() {
            const steps = parseInt(document.getElementById('stepSlider').value);
            
            const checkboxes = document.querySelectorAll('.account-checkbox:checked');
            const selectedAccountIds = Array.from(checkboxes).map(cb => parseInt(cb.value));
            
            if (selectedAccountIds.length === 0) {
                showAlert('请至少选择一个账号', 'error');
                return;
            }

            try {
                const response = await fetch('/api/steps/execute', {
                    method: 'POST',
                    headers: { 
                        'Content-Type': 'application/json',
                        'X-User-ID': currentUser.id
                    },
                    body: JSON.stringify({ 
                        steps,
                        account_ids: selectedAccountIds
                    })
                });

                const data = await response.json();

                if (data.success) {
                    showAlert(data.message, 'success');
                    loadUserData({ preserveAccountSelection: true }); // 重新加载数据但保持选择
                } else {
                    showAlert(data.message, 'error');
                }
            } catch (error) {
                showAlert('执行异常: ' + error.message, 'error');
            }
        }

        // 显示添加账号模态框
        function showAddAccountModal() {
            document.getElementById('addAccountModal').style.display = 'block';
        }

        // 处理添加账号
        async function handleAddAccount(e) {
            e.preventDefault();
            
            const username = document.getElementById('accountUsername').value.trim();
            const password = document.getElementById('accountPassword').value.trim();
            const nickname = document.getElementById('accountNickname').value.trim();
            
            if (!username || !password) {
                showAlert('请输入账号和密码', 'error');
                return;
            }

            try {
                const response = await fetch('/api/accounts', {
                    method: 'POST',
                    headers: { 
                        'Content-Type': 'application/json',
                        'X-User-ID': currentUser.id
                    },
                    body: JSON.stringify({ username, password, nickname })
                });

                const data = await response.json();

                if (data.success) {
                    showAlert('账号添加成功', 'success');
                    closeModal('addAccountModal');
                    document.getElementById('addAccountForm').reset();
                    loadAccounts();
                    loadStats();
                } else {
                    // 如果错误信息太长，进行截断显示
                    const errorMsg = data.message || '添加失败，请稍后重试';
                    showAlert(errorMsg, 'error');
                    console.error('添加账号错误:', data);
                }
            } catch (error) {
                showAlert('添加账号异常: ' + error.message, 'error');
                console.error('添加账号异常:', error);
            }
        }

        // 显示添加任务模态框
        function showAddTaskModal() {
            document.getElementById('addTaskModal').style.display = 'block';
            loadTaskAccounts();
        }

        // 加载任务账号列表
        async function loadTaskAccounts() {
            const accountsList = document.getElementById('taskAccountsList');

            if (accounts.length === 0) {
                accountsList.innerHTML = '<div class="text-muted">请先添加小米运动账号</div>';
                return;
            }

            accountsList.innerHTML = `
                <label class="checkbox-row mb-8">
                    <input type="checkbox" id="selectAllTaskAccounts" onclick="toggleSelectAllTaskAccounts()" class="checkbox-large">
                    <span class="font-semibold">全选/取消全选</span>
                </label>
                ${accounts.map(account => {
                    const nickname = account.nickname || account.username;
                    const maskedUsername = maskUsername(account.username);
                    return `
                        <label class="checkbox-row checkbox-tight">
                            <input type="checkbox" class="task-account-checkbox checkbox-large" value="${account.id}">
                            <span class="text-sm">${nickname} (${maskedUsername})</span>
                        </label>
                    `;
                }).join('')}
            `;

            // 添加全选复选框事件监听
            const selectAllCheckbox = document.getElementById('selectAllTaskAccounts');
            if (selectAllCheckbox) {
                selectAllCheckbox.addEventListener('change', function() {
                    const checkboxes = document.querySelectorAll('.task-account-checkbox');
                    checkboxes.forEach(cb => cb.checked = selectAllCheckbox.checked);
                });
            }

            // 添加账号复选框事件监听
            const accountCheckboxes = document.querySelectorAll('.task-account-checkbox');
            accountCheckboxes.forEach(cb => {
                cb.addEventListener('change', updateTaskSelectAllState);
            });
        }

        // 全选/取消全选任务账号
        function toggleSelectAllTaskAccounts() {
            const selectAll = document.getElementById('selectAllTaskAccounts');
            const checkboxes = document.querySelectorAll('.task-account-checkbox');
            checkboxes.forEach(cb => {
                cb.checked = selectAll.checked;
            });
        }

        // 更新任务账号全选状态
        function updateTaskSelectAllState() {
            const selectAll = document.getElementById('selectAllTaskAccounts');
            if (!selectAll) return;

            const checkboxes = document.querySelectorAll('.task-account-checkbox');
            if (checkboxes.length === 0) {
                selectAll.checked = false;
                return;
            }

            const allChecked = Array.from(checkboxes).every(cb => cb.checked);
            selectAll.checked = allChecked;
        }

        // 处理添加任务
        async function handleAddTask(e) {
            e.preventDefault();

            const name = document.getElementById('taskName').value.trim();
            const description = document.getElementById('taskDescription').value.trim();
            const cronSelect = document.getElementById('taskCron').value;
            const incrementType = document.getElementById('taskIncrementType').value;

            // 获取cron表达式
            let cronExpression;
            if (cronSelect === 'custom') {
                cronExpression = document.getElementById('customCron').value.trim();
                if (!cronExpression) {
                    showAlert('请输入自定义Cron表达式', 'error');
                    return;
                }
            } else {
                cronExpression = cronSelect;
            }

            // 获取选中的账号ID列表
            const selectedAccountCheckboxes = document.querySelectorAll('.task-account-checkbox:checked');
            const selectedAccountIds = Array.from(selectedAccountCheckboxes).map(cb => parseInt(cb.value));

            let steps, minIncrement, maxIncrement;

            if (incrementType === 'random') {
                steps = parseInt(document.getElementById('taskBaseSteps').value);
                minIncrement = parseInt(document.getElementById('taskMinIncrement').value);
                maxIncrement = parseInt(document.getElementById('taskMaxIncrement').value);

                if (minIncrement >= maxIncrement) {
                    showAlert('最大增长步数必须大于最小增长步数', 'error');
                    return;
                }
            } else {
                steps = parseInt(document.getElementById('taskSteps').value);
                minIncrement = 500;
                maxIncrement = 1000;
            }

            if (!name || !cronExpression) {
                showAlert('请输入任务名称和执行时间', 'error');
                return;
            }

            try {
                const response = await fetch('/api/tasks', {
                    method: 'POST',
                    headers: {
                        'Content-Type': 'application/json',
                        'X-User-ID': currentUser.id
                    },
                    body: JSON.stringify({
                        name,
                        description,
                        cron_expression: cronExpression,
                        steps,
                        increment_type: incrementType,
                        min_increment: minIncrement,
                        max_increment: maxIncrement,
                        account_ids: selectedAccountIds
                    })
                });

                const data = await response.json();

                if (data.success) {
                    showAlert('任务添加成功', 'success');
                    closeModal('addTaskModal');
                    loadTasks();
                    loadStats();
                } else {
                    showAlert(data.message, 'error');
                }
            } catch (error) {
                showAlert('添加任务异常: ' + error.message, 'error');
            }
        }

        // 修改账号
        function editAccount(accountId) {
            const account = accounts.find(acc => acc.id === accountId);
            if (!account) {
                showAlert('账号不存在', 'error');
                return;
            }

            // 填充表单
            document.getElementById('editAccountId').value = account.id;
            document.getElementById('editAccountUsername').value = account.username;
            document.getElementById('editAccountPassword').value = '';
            document.getElementById('editAccountNickname').value = account.nickname || '';
            document.getElementById('editAccountIsActive').value = account.is_active ? 'true' : 'false';

            // 显示模态框
            document.getElementById('editAccountModal').style.display = 'block';
        }

        // 处理修改账号表单
        async function handleEditAccount(e) {
            e.preventDefault();

            const accountId = document.getElementById('editAccountId').value;
            const username = document.getElementById('editAccountUsername').value.trim();
            const password = document.getElementById('editAccountPassword').value.trim();
            const nickname = document.getElementById('editAccountNickname').value.trim();
            const isActive = document.getElementById('editAccountIsActive').value === 'true';

            if (!username) {
                showAlert('请输入用户名', 'error');
                return;
            }

            // 准备更新数据
            const updateData = {
                username,
                nickname,
                is_active: isActive
            };

            // 只有在输入密码时才更新密码
            if (password) {
                updateData.password = password;
            }

            try {
                const response = await fetch(`/api/accounts/${accountId}`, {
                    method: 'PUT',
                    headers: {
                        'Content-Type': 'application/json',
                        'X-User-ID': currentUser.id
                    },
                    body: JSON.stringify(updateData)
                });

                const data = await response.json();

                if (data.success) {
                    showAlert('账号修改成功', 'success');
                    closeModal('editAccountModal');
                    loadAccounts();
                    loadStats();
                } else {
                    showAlert(data.message, 'error');
                }
            } catch (error) {
                showAlert('修改账号异常: ' + error.message, 'error');
            }
        }

        // 删除账号
        async function deleteAccount(accountId) {
            if (!confirm('确定要删除这个账号吗？')) return;

            try {
                const response = await fetch(`/api/accounts/${accountId}`, {
                    method: 'DELETE',
                    headers: { 'X-User-ID': currentUser.id }
                });

                const data = await response.json();

                if (data.success) {
                    showAlert('账号删除成功', 'success');
                    loadAccounts();
                    loadStats();
                } else {
                    showAlert(data.message, 'error');
                }
            } catch (error) {
                showAlert('删除账号异常: ' + error.message, 'error');
            }
        }

        // 删除任务
        async function deleteTask(taskId) {
            if (!confirm('确定要删除这个任务吗？')) return;

            try {
                const response = await fetch(`/api/tasks/${taskId}`, {
                    method: 'DELETE',
                    headers: { 'X-User-ID': currentUser.id }
                });

                const data = await response.json();

                if (data.success) {
                    showAlert('任务删除成功', 'success');
                    loadTasks();
                    loadStats();
                } else {
                    showAlert(data.message, 'error');
                }
            } catch (error) {
                showAlert('删除任务异常: ' + error.message, 'error');
            }
        }

        // 关闭模态框
        function closeModal(modalId) {
            document.getElementById(modalId).style.display = 'none';
        }

        // 退出登录
        function logout() {
            localStorage.removeItem('mimotion_user');
            currentUser = null;
            showLoginPage();
        }

        // 显示提示信息（右上角Toast）
        function showAlert(message, type = 'info') {
            const toastContainer = document.getElementById('toastContainer');

            // 创建toast元素
            const toast = document.createElement('div');
            toast.className = `toast toast-${type}`;

            // 设置图标
            const iconMap = {
                'success': '✓',
                'error': '✕',
                'info': 'ℹ'
            };

            // 设置图标
            const icon = document.createElement('div');
            icon.className = 'toast-icon';
            icon.textContent = iconMap[type] || 'ℹ';

            // 设置消息
            const messageDiv = document.createElement('div');
            messageDiv.className = 'toast-message';
            messageDiv.textContent = message;

            // 设置关闭按钮
            const closeBtn = document.createElement('button');
            closeBtn.className = 'toast-close';
            closeBtn.innerHTML = '×';
            closeBtn.onclick = () => hideToast(toast);

            // 组装toast
            toast.appendChild(icon);
            toast.appendChild(messageDiv);
            toast.appendChild(closeBtn);

            // 添加到容器
            toastContainer.appendChild(toast);

            // 显示动画
            setTimeout(() => {
                toast.classList.add('show');
            }, 100);

            // 自动隐藏
            setTimeout(() => {
                hideToast(toast);
            }, 3000);
        }

        // 隐藏toast
        function hideToast(toast) {
            toast.classList.remove('show');
            toast.classList.add('hide');

            // 动画完成后移除元素
            setTimeout(() => {
                if (toast.parentNode) {
                    toast.parentNode.removeChild(toast);
                }
            }, 300);
        }

        // 切换步数类型显示
        function toggleIncrementFields() {
            const incrementType = document.getElementById('taskIncrementType').value;
            const fixedGroup = document.getElementById('fixedStepsGroup');
            const randomGroup = document.getElementById('randomStepsGroup');
            const isRandom = incrementType === 'random';

            fixedGroup.classList.toggle('hidden', isRandom);
            randomGroup.classList.toggle('hidden', !isRandom);
        }

        // 处理cron表达式变化
        function handleCronChange() {
            const cronSelect = document.getElementById('taskCron');
            const customCronGroup = document.getElementById('customCronGroup');
            const customCronInput = document.getElementById('customCron');

            const isCustom = cronSelect.value === 'custom';
            customCronGroup.classList.toggle('hidden', !isCustom);
            customCronInput.required = isCustom;

            if (!isCustom) {
                customCronInput.value = '';
            }
        }

        // 处理修改任务的cron表达式变化
        function handleEditCronChange() {
            const cronSelect = document.getElementById('editTaskCron');
            const customCronGroup = document.getElementById('editCustomCronGroup');
            const customCronInput = document.getElementById('editCustomCron');

            const isCustom = cronSelect.value === 'custom';
            customCronGroup.classList.toggle('hidden', !isCustom);
            customCronInput.required = isCustom;

            if (!isCustom) {
                customCronInput.value = '';
            }
        }

        // 切换修改任务的步数类型显示
        function toggleEditIncrementFields() {
            const incrementType = document.getElementById('editTaskIncrementType').value;
            const fixedGroup = document.getElementById('editFixedStepsGroup');
            const randomGroup = document.getElementById('editRandomStepsGroup');
            const isRandom = incrementType === 'random';

            fixedGroup.classList.toggle('hidden', isRandom);
            randomGroup.classList.toggle('hidden', !isRandom);
        }

        // 工具函数
        function maskUsername(username) {
            if (!username) return '';
            if (username.includes('@')) {
                const parts = username.split('@');
                const name = parts[0];
                if (name.length <= 3) {
                    return name[0] + '***@' + parts[1];
                }
                return name.substring(0, 2) + '***' + name.substring(name.length - 1) + '@' + parts[1];
            } else if (username.length > 7) {
                return username.substring(0, 3) + '****' + username.substring(username.length - 4);
            } else {
                const len = Math.max(Math.floor(username.length / 3), 1);
                return username.substring(0, len) + '***' + username.substring(username.length - len);
            }
        }

        function formatCronExpression(cron) {
            const expressions = {
                '*/30 * * * *': '每30分钟',
                '0 */1 * * *': '每1小时',
                '0 */2 * * *': '每2小时',
                '0 */6 * * *': '每6小时',
                '0 9 * * *': '每天 09:00',
                '0 11 * * *': '每天 11:00',
                '0 12 * * *': '每天 12:00',
                '0 18 * * *': '每天 18:00',
                '0 21 * * *': '每天 21:00',
                '30 9,18 * * *': '每天 09:30 和 18:30',
                '0 9,14,20 * * *': '每天 09:00、14:00、20:00'
            };

            // 如果是自定义表达式，返回原值
            if (expressions[cron]) {
                return expressions[cron];
            }

            // 尝试解析简单格式
            const parts = cron.split(' ');
            if (parts.length === 5) {
                // 标准格式：分 时 日 月 星期
                const [minute, hour, day, month, weekday] = parts;

                // 每X分钟
                if (minute.startsWith('*/') && hour === '*' && day === '*' && month === '*' && weekday === '*') {
                    const interval = minute.substring(2);
                    return `每${interval}分钟`;
                }

                // 每X小时
                if (minute === '0' && hour.startsWith('*/') && day === '*' && month === '*' && weekday === '*') {
                    const interval = hour.substring(2);
                    return `每${interval}小时`;
                }

                // 每天指定时间
                if (day === '*' && month === '*' && weekday === '*' && hour !== '*') {
                    if (hour.includes(',')) {
                        const hours = hour.split(',').map(h => h.padStart(2, '0')).join('、');
                        if (minute === '0') {
                            return `每天 ${hours}:00`;
                        } else {
                            return `每天 ${hours}:${minute.padStart(2, '0')}`;
                        }
                    } else {
                        const hourStr = hour.padStart(2, '0');
                        if (minute === '0') {
                            return `每天 ${hourStr}:00`;
                        } else {
                            return `每天 ${hourStr}:${minute.padStart(2, '0')}`;
                        }
                    }
                }
            } else if (parts.length === 6) {
                // Quartz格式：秒 分 时 日 月 星期
                const [second, minute, hour, day, month, weekday] = parts;

                // 每天指定时间（忽略秒）
                if (day === '*' && month === '*' && weekday === '*' && hour !== '*') {
                    if (hour.includes(',')) {
                        const hours = hour.split(',').map(h => h.padStart(2, '0')).join('、');
                        if (minute === '0' && second === '0') {
                            return `每天 ${hours}:00`;
                        } else if (second === '0') {
                            return `每天 ${hours}:${minute.padStart(2, '0')}`;
                        } else {
                            return `每天 ${hours}:${minute.padStart(2, '0')}:${second.padStart(2, '0')}`;
                        }
                    } else {
                        const hourStr = hour.padStart(2, '0');
                        const minuteStr = minute.padStart(2, '0');
                        const secondStr = second.padStart(2, '0');
                        if (second === '0') {
                            return `每天 ${hourStr}:${minuteStr}`;
                        } else {
                            return `每天 ${hourStr}:${minuteStr}:${secondStr}`;
                        }
                    }
                }
            }

            return cron;
        }

        function formatDateTime(dateString) {
            if (!dateString) return '';
            const date = new Date(dateString);
            if (Number.isNaN(date.getTime())) {
                return dateString;
            }
            return date.toLocaleString('zh-CN', {
                hour12: false,
                year: 'numeric',
                month: '2-digit',
                day: '2-digit',
                hour: '2-digit',
                minute: '2-digit',
                second: '2-digit'
            });
        }

        // 点击模态框外部关闭
        window.onclick = function(event) {
            const modals = document.querySelectorAll('.modal');
            modals.forEach(modal => {
                if (event.target === modal) {
                    modal.style.display = 'none';
                }
            });
        }

        // ==================== 代理管理函数 ====================

        // 加载并显示代理状态
        async function updateProxyStatus() {
            try {
                const response = await fetch('/api/system/proxy-status', {
                    headers: { 'X-User-ID': currentUser.id }
                });

                const data = await response.json();
                const statusEl = document.getElementById('proxyStatusText');

                if (data.proxy_enabled) {
                    statusEl.innerHTML = `✅ 正在使用代理<br/>地址: <strong>${data.current_proxy}</strong>`;
                } else {
                    statusEl.innerHTML = `⚪ 禁用代理（直连模式）`;
                }

                renderProxyList(data.backup_proxies || [], data.current_proxy);
            } catch (error) {
                console.error('[代理管理] 获取代理状态失败:', error);
                document.getElementById('proxyStatusText').innerHTML = `❌ 无法获取代理状态`;
                renderProxyList([], null);
            }
        }


        function renderProxyList(list, current) {
            const listEl = document.getElementById('proxyList');
            const emptyEl = document.getElementById('proxyListEmpty');

            if (!list || list.length === 0) {
                listEl.innerHTML = '';
                listEl.classList.add('hidden');
                emptyEl.classList.remove('hidden');
                return;
            }

            listEl.classList.remove('hidden');
            emptyEl.classList.add('hidden');
            listEl.innerHTML = '';
            list.forEach(proxy => {
                const item = document.createElement('li');
                const isActive = current && proxy === current;

                item.className = `proxy-list-item${isActive ? ' proxy-list-item-active' : ''}`;

                const info = document.createElement('div');
                info.className = 'proxy-list-item-info';

                const proxyText = document.createElement('span');
                proxyText.textContent = proxy;
                info.appendChild(proxyText);

                if (isActive) {
                    const status = document.createElement('span');
                    status.className = 'proxy-list-item-status';
                    status.textContent = '(当前)';
                    info.appendChild(status);
                }

                const actions = document.createElement('div');
                actions.className = 'proxy-list-actions';

                if (!isActive) {
                    const switchBtn = document.createElement('button');
                    switchBtn.type = 'button';
                    switchBtn.className = 'btn btn-secondary btn-compact';
                    switchBtn.textContent = '启用';
                    switchBtn.onclick = () => switchProxy(proxy);
                    actions.appendChild(switchBtn);
                }

                const testBtn = document.createElement('button');
                testBtn.type = 'button';
                testBtn.className = 'btn btn-primary btn-compact';
                testBtn.textContent = '检测';
                testBtn.onclick = () => testProxy(proxy);
                actions.appendChild(testBtn);

                const removeBtn = document.createElement('button');
                removeBtn.type = 'button';
                removeBtn.className = 'btn btn-danger btn-compact';
                removeBtn.textContent = '删除';
                removeBtn.onclick = () => removeProxy(proxy);
                actions.appendChild(removeBtn);

                item.appendChild(info);
                item.appendChild(actions);
                listEl.appendChild(item);
            });
        }


        async function refreshProxyNow(buttonEl) {
            const btn = buttonEl;
            if (btn) {
                btn.disabled = true;
                btn.textContent = '🔄 刷新中...';
            }

            try {
                await updateProxyStatus();
                showAlert('✓ 代理状态已刷新', 'success');
            } catch (error) {
                showAlert('✗ 刷新代理异常: ' + error.message, 'error');
            } finally {
                if (btn) {
                    btn.disabled = false;
                    btn.textContent = '🔄 刷新状态';
                }
            }
        }


        function openProxyModal() {
            document.getElementById('proxyModal').style.display = 'block';
            document.getElementById('proxyModalInput').value = '';
            const status = document.getElementById('proxyModalStatus');
            status.textContent = '';
            status.style.color = '';
            const applyBtn = document.getElementById('proxyModalApply');
            if (applyBtn) {
                applyBtn.disabled = false;
                applyBtn.textContent = '✔ 应用';
            }
            const disableBtn = document.getElementById('proxyDisableButton');
            if (disableBtn) {
                disableBtn.disabled = false;
                disableBtn.textContent = '✖ 禁用代理（直连）';
            }
        }


        function closeProxyModal() {
            document.getElementById('proxyModal').style.display = 'none';
        }


        async function setProxyManually() {
            const proxyUrl = document.getElementById('proxyModalInput').value.trim();
            const btn = document.getElementById('proxyModalApply');
            const status = document.getElementById('proxyModalStatus');
            btn.disabled = true;
            btn.textContent = '⏳ 设置中...';
            status.textContent = '';

            try {
                const response = await fetch('/api/system/set-proxy', {
                    method: 'POST',
                    headers: {
                        'Content-Type': 'application/json',
                        'X-User-ID': currentUser.id
                    },
                    body: JSON.stringify({
                        proxy_url: proxyUrl || null
                    })
                });

                const data = await response.json();

                if (data.success) {
                    showAlert(proxyUrl ? `✓ 代理已启用: ${data.proxy}` : '✓ 已禁用代理（直连模式）', 'success');
                    renderProxyList(data.backup_proxies || [], data.proxy || data.current_proxy || null);
                    updateProxyStatus();
                    closeProxyModal();
                } else {
                    showAlert('✗ 设置代理失败: ' + data.message, 'error');
                    status.textContent = data.message;
                    status.style.color = '#dc2626';
                }
            } catch (error) {
                showAlert('✗ 设置代理异常: ' + error.message, 'error');
                status.textContent = '设置失败: ' + error.message;
                status.style.color = '#dc2626';
            } finally {
                btn.disabled = false;
                btn.textContent = '✔ 应用';
            }
        }


        async function disableProxy() {
            const btn = document.getElementById('proxyDisableButton');
            const status = document.getElementById('proxyModalStatus');
            btn.disabled = true;
            btn.textContent = '⏳ 禁用中...';
            status.textContent = '';

            try {
                const response = await fetch('/api/system/set-proxy', {
                    method: 'POST',
                    headers: {
                        'Content-Type': 'application/json',
                        'X-User-ID': currentUser.id
                    },
                    body: JSON.stringify({ proxy_url: null })
                });

                const data = await response.json();
                if (data.success) {
                    showAlert('✓ 已禁用代理（直连模式）', 'success');
                    renderProxyList(data.backup_proxies || [], null);
                    updateProxyStatus();
                    closeProxyModal();
                } else {
                    status.textContent = data.message;
                    status.style.color = '#dc2626';
                }
            } catch (error) {
                status.textContent = '禁用失败: ' + error.message;
                status.style.color = '#dc2626';
            } finally {
                btn.disabled = false;
                btn.textContent = '✖ 禁用代理（直连）';
            }
        }


        async function addProxyToBackup() {
            const input = document.getElementById('proxyModalInput').value.trim();
            const status = document.getElementById('proxyModalStatus');

            if (!input) {
                status.textContent = '请输入代理地址';
                status.style.color = '#dc2626';
                return;
            }

            try {
                const response = await fetch('/api/system/proxy-backups', {
                    method: 'POST',
                    headers: {
                        'Content-Type': 'application/json',
                        'X-User-ID': currentUser.id
                    },
                    body: JSON.stringify({ proxy_url: input })
                });

                const data = await response.json();
                if (data.success) {
                    status.textContent = '已添加到备选列表';
                    status.style.color = '#16a34a';
                    document.getElementById('proxyModalInput').value = '';
                    renderProxyList(data.backup_proxies, data.current_proxy);
                    updateProxyStatus();
                } else {
                    status.textContent = data.message;
                    status.style.color = '#dc2626';
                }
            } catch (error) {
                status.textContent = '添加失败: ' + error.message;
                status.style.color = '#dc2626';
            }
        }


        async function removeProxy(proxyUrl) {
            if (!confirm(`确定移除代理 ${proxyUrl} 吗?`)) {
                return;
            }

            try {
                const response = await fetch('/api/system/proxy-backups', {
                    method: 'DELETE',
                    headers: {
                        'Content-Type': 'application/json',
                        'X-User-ID': currentUser.id
                    },
                    body: JSON.stringify({ proxy_url: proxyUrl })
                });

                const data = await response.json();
                if (data.success) {
                    showAlert('✓ 已移除代理', 'success');
                    renderProxyList(data.backup_proxies, data.current_proxy);
                    updateProxyStatus();
                } else {
                    showAlert('✗ 移除失败: ' + data.message, 'error');
                }
            } catch (error) {
                showAlert('✗ 移除代理异常: ' + error.message, 'error');
            }
        }


        async function switchProxy(proxyUrl) {
            try {
                const response = await fetch('/api/system/proxy-switch', {
                    method: 'POST',
                    headers: {
                        'Content-Type': 'application/json',
                        'X-User-ID': currentUser.id
                    },
                    body: JSON.stringify({ proxy_url: proxyUrl })
                });

                const data = await response.json();
                if (data.success) {
                    showAlert('✓ 代理已切换', 'success');
                    renderProxyList(data.backup_proxies, data.current_proxy);
                    updateProxyStatus();
                } else {
                    showAlert('✗ 切换失败: ' + data.message, 'error');
                }
            } catch (error) {
                showAlert('✗ 切换代理异常: ' + error.message, 'error');
            }
        }


        async function testProxy(proxyUrl) {
            try {
                const response = await fetch('/api/system/proxy-test', {
                    method: 'POST',
                    headers: {
                        'Content-Type': 'application/json',
                        'X-User-ID': currentUser.id
                    },
                    body: JSON.stringify({ proxy_url: proxyUrl })
                });

                const data = await response.json();
                if (data.success) {
                    showAlert(data.available ? '✓ 代理可用' : '✗ 代理不可用', data.available ? 'success' : 'error');
                } else {
                    showAlert('✗ 检测失败: ' + data.message, 'error');
                }
            } catch (error) {
                showAlert('✗ 检测代理异常: ' + error.message, 'error');
            }
        }

        // 页面加载完成后初始化代理状态
        const originalLoadUserData = window.loadUserData || function() {};
        window.loadUserData = async function() {
            await originalLoadUserData();
            updateProxyStatus();
        };