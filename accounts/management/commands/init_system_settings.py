"""
初始化系统设置默认值的命令
用于将硬编码的配置值迁移到数据库
"""
from django.core.management.base import BaseCommand
from accounts.models import SystemSettings


class Command(BaseCommand):
    help = '初始化系统设置默认值'

    def handle(self, *args, **options):
        settings = [
            # 虚拟币相关设置
            {'key': 'post_cost', 'value': '5', 'description': '普通发帖消耗虚拟币数量'},
            {'key': 'job_post_cost', 'value': '3', 'description': '兼职任务发帖消耗虚拟币数量'},
            {'key': 'qa_post_cost', 'value': '5', 'description': '问答发帖消耗虚拟币数量'},
            
            # 任务相关设置
            {'key': 'task_default_limit', 'value': '1', 'description': '任务默认人数限制'},
            {'key': 'task_deadline_hours', 'value': '6', 'description': '任务默认完成时限（小时）'},
            {'key': 'task_overdue_penalty', 'value': '100', 'description': '任务超时处罚虚拟币数量'},
            
            # 问答相关设置
            {'key': 'answer_accept_cost', 'value': '2', 'description': '采纳答案消耗虚拟币数量'},
            
            # 绿植相关设置
            {'key': 'plant_naming_price', 'value': '100', 'description': '植物命名价格'},
            
            # 土壤区域默认设置
            {'key': 'soil_default_price', 'value': '200', 'description': '土壤区域默认价格'},
            {'key': 'soil_default_radius', 'value': '30', 'description': '土壤区域默认半径'},
            {'key': 'soil_default_area_size', 'value': '10.0', 'description': '土壤区域默认面积'},
            
            # 虚拟币奖励设置
            {'key': 'story_like_reward', 'value': '1', 'description': '故事被点赞奖励虚拟币'},
            {'key': 'story_reward_max', 'value': '50', 'description': '单次打赏虚拟币最大数量'},
            {'key': 'first_login_reward', 'value': '10', 'description': '首次登录奖励虚拟币'},
            {'key': 'daily_login_reward', 'value': '10', 'description': '每日登录奖励虚拟币'},
            {'key': 'daily_checkin_reward', 'value': '10', 'description': '每日签到基础奖励虚拟币'},
            {'key': 'daily_checkin_streak_bonus', 'value': '0', 'description': '连续签到额外虚拟币'},
            
            # 充值比例设置
            {'key': 'coin_exchange_rate', 'value': '1', 'description': '虚拟币兑换比例（1元=多少币）'},
            
            # 交易设置
            {'key': 'flea_market_fee_percent', 'value': '5', 'description': '跳蚤市场交易手续费百分比'},
        ]
        
        created_count = 0
        updated_count = 0
        
        for setting in settings:
            obj, created = SystemSettings.objects.update_or_create(
                key=setting['key'],
                defaults={
                    'value': setting['value'],
                    'description': setting['description']
                }
            )
            if created:
                created_count += 1
                self.stdout.write(self.style.SUCCESS(f'创建: {setting["key"]} = {setting["value"]}'))
            else:
                updated_count += 1
                self.stdout.write(self.style.WARNING(f'更新: {setting["key"]} = {setting["value"]}'))
        
        self.stdout.write(self.style.SUCCESS(f'\n完成! 共创建 {created_count} 项, 更新 {updated_count} 项系统设置'))
        
        # 显示所有当前设置
        self.stdout.write(self.style.SUCCESS('\n当前系统设置:'))
        for s in SystemSettings.objects.all():
            self.stdout.write(f'  {s.key}: {s.value} ({s.description})')

