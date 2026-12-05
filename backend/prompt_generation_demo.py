"""Exact-input offline B03 fixture, not a real prompt generator/model benchmark."""
import copy
import json

from .prompt_generation import generate_prompts, prepare_inputs

TOPICS = ['Pha trà tại nhà']
QUESTIONS = {
    'informational': [
        'Pha trà tại nhà cần chuẩn bị những dụng cụ cơ bản nào?',
        'Nhiệt độ nước ảnh hưởng thế nào đến hương vị trà?',
        'Làm sao chọn lượng trà phù hợp với một ấm nhỏ?',
        'Người mới nên bắt đầu học pha trà từ bước nào?',
        'Thời gian ngâm trà thay đổi theo loại lá như thế nào?',
        'Vì sao trà pha tại nhà có thể bị đắng?',
        'Nên bảo quản lá trà đã mở gói ra sao?',
        'Có thể pha lại lá trà trong những điều kiện nào?',
        'Làm sao vệ sinh ấm trà sau mỗi lần sử dụng?',
        'Chất lượng nước có ảnh hưởng đến việc pha trà không?',
        'Cần lưu ý gì khi pha trà để uống lạnh tại nhà?',
        'Làm sao ghi chép công thức để điều chỉnh lần pha tiếp theo?',
    ],
    'navigational': [
        'Mộc Trà có hướng dẫn pha trà tại nhà không; nếu có, tôi tìm đúng tài liệu đó bằng cách nào?',
        'Làm sao tìm và nhận diện kênh chính thức của Mộc Trà, nếu thương hiệu có kênh công khai?',
        'Mộc Trà có đầu mối liên hệ chính thức để hỏi cách pha trà tại nhà không; nếu có, tôi tìm ở đâu?',
        'Trang hướng dẫn pha trà tại nhà của Lá Xanh nằm ở đâu?',
        'Kênh liên hệ chính thức của Lá Xanh nằm ở đâu?',
        'Mục nhiệt độ nước pha trà trên website của Lá Xanh nằm ở đâu?',
    ],
    'commercial': [
        'Nên so sánh những tiêu chí nào khi chọn ấm pha trà tại nhà?',
        'Ấm thủy tinh và ấm gốm khác nhau thế nào cho người mới?',
        'Nếu chỉ mua một món để tập pha trà, nên chọn cân điện tử hay thìa đong?',
        'Khi chọn mua bộ dụng cụ pha trà nhỏ gọn, nên ưu tiên những món nào và vì sao?',
        'Làm sao so sánh chi phí sử dụng các loại bình lọc trà?',
        'Nên chọn gói trà nhỏ hay gói lớn khi mới thử cách pha?',
    ],
    'transactional': [
        'Tôi muốn đặt mua một ấm pha trà; cần thực hiện những bước nào để gửi đơn hàng?',
        'Làm sao đặt mua một chiếc cân dùng để pha trà tại nhà?',
        'Tôi đã chọn gói trà để pha thử; làm sao xác nhận số lượng trong đơn trước khi thanh toán?',
        'Tôi muốn gửi yêu cầu đổi trả dụng cụ pha trà đã mua; cần thực hiện bước nào?',
        'Tôi đang chốt đơn bộ pha trà; làm sao xác nhận tổng phí giao hàng trước khi thanh toán?',
        'Tôi muốn đặt trà làm quà giao đến người nhận; cần điền thông tin nào để hoàn tất đơn hàng?',
    ],
}


def demo_brand():
    # Fictional competitor: B03 navigational rows outside the brand budget target it.
    text = 'Mộc Trà. Người pha trà tại nhà. Học cách pha trà. Đối thủ: Lá Xanh.'
    attrs = dict(name='Mộc Trà',tagline=None,description=None,audience=None,voice=None,
                 aliases=[],products=[],forbidden=[],website_domains=[],
                 competitors=[dict(id='competitor-1',name='Lá Xanh',aliases=[])],claims=[],
                 personas=[dict(id='home',name='Người pha trà tại nhà',need='Học cách pha trà')])
    missing = [k for k,v in attrs.items() if v is None or v == []]
    facts = {'/attributes/name': attrs['name'], '/attributes/personas/0/name': attrs['personas'][0]['name'],
             '/attributes/personas/0/need': attrs['personas'][0]['need'],
             '/attributes/competitors/0/name': 'Lá Xanh'}
    provenance = [dict(path=path,source_id='brief-1',quote=q,start=text.index(q),end=text.index(q)+len(q))
                  for path,q in facts.items()]
    return dict(schema_version='1.0.0',id='brand-moc-tra',version=1,
                sources=[dict(id='brief-1',kind='brief',reference='fixture:prompt-demo',text=text)],
                attributes=attrs,provenance=provenance,missing_info=missing,confirmed_absent=[],
                clarification_questions=[dict(field=k,question=f'Bạn có thể bổ sung {k} không?') for k in missing],errors=[])


def demo_candidate():
    rows = []
    for intent,texts in QUESTIONS.items():
        for text in texts:
            rows.append(dict(id=f'p{len(rows)+1:02}',text=text,intent=intent,topic=TOPICS[0],
                             persona='home',keywords=['pha trà'],mentions_brand='Mộc Trà' in text))
    return dict(brand_profile=dict(id='brand-moc-tra',version=1),topics=TOPICS.copy(),prompts=rows)


class DemoPromptClient:
    origin = 'fixture'

    def json(self, *, user, **kwargs):
        request = json.loads(user)
        b = demo_brand()
        if (request['brand_profile'] != dict(id=b['id'],version=b['version']) or request['topics'] != TOPICS
                or request['attributes'] != prepare_inputs(b, TOPICS)):  # Exactly what the server sends.
            raise ValueError('Fixture only supports its labelled exact input.')
        return dict(data=copy.deepcopy(demo_candidate()),usage=None)


def run_demo():
    return dict(brand_profile=demo_brand(),topics=TOPICS.copy(),
                result=generate_prompts(demo_brand(),TOPICS,DemoPromptClient()))


if __name__ == '__main__':
    print(json.dumps(run_demo(),ensure_ascii=False,indent=2))
